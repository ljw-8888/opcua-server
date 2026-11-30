"""Workbook-based OPC UA test server and simulated values."""

import asyncio
import contextlib
import ipaddress
import json
import logging
import math
from pathlib import Path
import random
from datetime import datetime, timezone

from asyncua import Server, ua

ROOT = Path(__file__).resolve().parent
NAMESPACE = "urn:hd:opcua:test:v1"
HEARTBEAT = "System/Heartbeat"
LOG = logging.getLogger(__name__)



def load_tags():
    tags = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))["tags"]
    identifiers = [tag["identifier"] for tag in tags]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Duplicate data identifiers")
    for tag in tags:
        if not math.isfinite(tag["baseline"]):
            raise ValueError("Non-finite baseline")
    return tags


def endpoint(host, port):
    address = ipaddress.ip_address(host.strip())
    if address.version != 4 or not (address.is_private or address.is_loopback):
        raise ValueError("This test build accepts private IPv4 addresses only")
    port = int(port)
    if not 1024 <= port <= 65535:
        raise ValueError("Port must be 1024..65535")
    return f"opc.tcp://{address}:{port}/hd/"


def interval(value, name):
    value = float(value)
    if not math.isfinite(value) or not 0.2 <= value <= 3600:
        raise ValueError(f"{name} must be 0.2..3600 seconds")
    return value


def simulated_values(tags, variation, rng):
    """Perturb baseline values; preserve the spreadsheet's derived relations."""
    result = {}
    for tag in tags:
        metric = tag["metric"]
        if metric in {"LiquidFraction", "Velocity", "LevelM"}:
            continue
        base = tag["baseline"]
        span = max(abs(base), 1.0) * variation / 100
        value = base + rng.uniform(-span, span)
        if metric == "VaporFraction":
            value = min(1.0, max(0.0, value))
        elif metric == "LevelPct":
            value = min(100.0, max(0.0, value))
        elif metric != "Temperature":
            value = max(0.0, value)
        result[tag["identifier"]] = value
    for tag in tags:
        key = tag["identifier"]
        prefix = key.rsplit("/", 1)[0]
        if tag["metric"] == "LiquidFraction":
            result[key] = 1.0 - result[prefix + "/VaporFraction"]
        elif tag["metric"] == "Velocity":
            area = math.pi / 4 * (tag["inner_diameter_mm"] / 1000) ** 2
            result[key] = result[prefix + "/VolumeFlow"] / (3600 * area)
        elif tag["metric"] == "LevelM":
            result[key] = tag["height_m"] * result[prefix + "/LevelPct"] / 100
    return result


class Simulator:
    def __init__(self):
        self.tags = load_tags()
        self.state = "Stopped"
        self.error = ""
        self.values = {}
        self.counter = 0
        self.paused = False
        self.update_seconds = 1.0
        self.variation = 5.0
        self.task = None
        self._server = None

    def start(self, host, port, seconds, variation):
        if self.task and not self.task.done():
            raise ValueError("Server is already running")
        url = endpoint(host, port)
        self.update_seconds = interval(seconds, "Update interval")
        variation = float(variation)
        if not math.isfinite(variation) or not 0 <= variation <= 30:
            raise ValueError("Variation must be 0..30 percent")
        self.variation = variation
        self.error = ""
        self.state = "Starting"
        self.task = asyncio.create_task(self._run(url))

    async def _run(self, url):
        server = Server()
        started = False
        try:
            await server.init()
            server.set_endpoint(url)
            server.set_server_name("HD OPC UA Internal Test")
            server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
            server.set_identity_tokens([ua.AnonymousIdentityToken])
            ns = await server.register_namespace(NAMESPACE)
            root = await server.nodes.objects.add_object(ua.NodeId("Telemetry", ns), "Telemetry")
            nodes = {}
            for tag in self.tags:
                node = await root.add_variable(
                    ua.NodeId(tag["identifier"], ns), tag["identifier"],
                    ua.Variant(tag["baseline"], ua.VariantType.Double),
                )
                await node.add_property(ns, "Unit", tag["unit"])
                nodes[tag["identifier"]] = node
            heartbeat = await root.add_variable(
                ua.NodeId(HEARTBEAT, ns), HEARTBEAT,
                ua.Variant(0, ua.VariantType.UInt64),
            )
            await server.start()
            started = True
            self._server = server
            self.state = "Running"
            LOG.info("Server listening on %s (%s values)", url, len(nodes))
            rng = random.Random()
            self.counter = 0
            while True:
                if not self.paused:
                    self.values = simulated_values(self.tags, self.variation, rng)
                    timestamp = datetime.now(timezone.utc)
                    for key, value in self.values.items():
                        await nodes[key].write_value(ua.DataValue(
                            Value=ua.Variant(value, ua.VariantType.Double),
                            StatusCode=ua.StatusCode(ua.StatusCodes.Good),
                            SourceTimestamp=timestamp,
                        ))
                    self.counter += 1
                    await heartbeat.write_value(ua.DataValue(
                        Value=ua.Variant(self.counter, ua.VariantType.UInt64),
                        SourceTimestamp=timestamp,
                    ))
                await asyncio.sleep(self.update_seconds)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.error = str(exc)
            LOG.exception("Server failed")
        finally:
            if started:
                await server.stop()
            self._server = None
            self.state = "Stopped"

    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task
        self.paused = False
