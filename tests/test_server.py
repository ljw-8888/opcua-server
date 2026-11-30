import asyncio
import math
from pathlib import Path
import random
import signal
import socket
import sys
import tempfile
import unittest

from asyncua import Client, ua

from telemetry import HEARTBEAT, NAMESPACE, Simulator, endpoint, load_tags, simulated_values


class SimulationTests(unittest.TestCase):
    def test_input_validation(self):
        self.assertEqual(endpoint("127.0.0.1", 4840), "opc.tcp://127.0.0.1:4840/hd/")
        for host, port in [("8.8.8.8", 4840), ("::1", 4840), ("bad-ip", 4840),
                           ("127.0.0.1", 80), ("127.0.0.1", 65536)]:
            with self.subTest(host=host, port=port), self.assertRaises(ValueError):
                endpoint(host, port)
        for seconds, variation in [(0.1, 5), (float("nan"), 5), (1, -1), (1, 31), (1, float("inf"))]:
            with self.subTest(seconds=seconds, variation=variation), self.assertRaises(ValueError):
                Simulator().start("127.0.0.1", 4840, seconds, variation)

    def test_data_and_derived_relations(self):
        tags = load_tags()
        self.assertEqual(len(tags), 112)
        for variation in (0, 5, 30):
            values = simulated_values(tags, variation, random.Random(42))
            self.assertEqual(set(values), {tag["identifier"] for tag in tags})
            for tag in tags:
                value = values[tag["identifier"]]
                prefix = tag["identifier"].rsplit("/", 1)[0]
                self.assertTrue(math.isfinite(value))
                if tag["metric"] == "LiquidFraction":
                    self.assertAlmostEqual(value + values[prefix + "/VaporFraction"], 1)
                elif tag["metric"] == "Velocity":
                    area = math.pi / 4 * (tag["inner_diameter_mm"] / 1000) ** 2
                    self.assertAlmostEqual(value, values[prefix + "/VolumeFlow"] / (3600 * area))
                elif tag["metric"] == "LevelM":
                    self.assertAlmostEqual(value, tag["height_m"] * values[prefix + "/LevelPct"] / 100)
                elif variation == 0:
                    self.assertAlmostEqual(value, tag["baseline"])


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_cli_read_subscription_and_shutdown(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        script = Path(__file__).resolve().parents[1] / "sender.py"
        with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryFile() as log:
            process = await asyncio.create_subprocess_exec(
                sys.executable, str(script), "--host", "127.0.0.1", "--port", str(port),
                "--interval", "0.2", cwd=cwd, stdout=log, stderr=log,
            )
            try:
                for _ in range(150):
                    if process.returncode is not None:
                        log.seek(0)
                        self.fail(log.read().decode())
                    try:
                        _, writer = await asyncio.open_connection("127.0.0.1", port)
                        writer.close()
                        await writer.wait_closed()
                        break
                    except OSError:
                        await asyncio.sleep(0.1)
                else:
                    self.fail("Server did not start within 15 seconds")

                async with Client(f"opc.tcp://127.0.0.1:{port}/hd/", timeout=5) as client:
                    ns = await client.get_namespace_index(NAMESPACE)
                    root = client.get_node(ua.NodeId("Telemetry", ns))
                    self.assertEqual(len(await root.get_children()), 113)
                    for tag in load_tags():
                        node = client.get_node(ua.NodeId(tag["identifier"], ns))
                        dv = await node.read_data_value()
                        self.assertTrue(dv.StatusCode.is_good())
                        self.assertEqual(dv.Value.VariantType, ua.VariantType.Double)
                        self.assertIsNotNone(dv.SourceTimestamp)
                        self.assertNotIn(ua.AccessLevel.CurrentWrite, await node.get_user_access_level())
                        unit = await node.get_child(f"{ns}:Unit")
                        self.assertEqual(await unit.read_value(), tag["unit"])

                    heartbeat = client.get_node(ua.NodeId(HEARTBEAT, ns))
                    initial = await heartbeat.read_value()
                    updated = asyncio.Event()

                    class Handler:
                        def datachange_notification(self, node, value, data):
                            if value > initial:
                                updated.set()

                    subscription = await client.create_subscription(100, Handler())
                    try:
                        await subscription.subscribe_data_change(heartbeat)
                        await asyncio.wait_for(updated.wait(), timeout=5)
                        self.assertGreater(await heartbeat.read_value(), initial)
                        with self.assertRaises(ua.UaStatusCodeError):
                            await heartbeat.write_value(ua.Variant(0, ua.VariantType.UInt64))
                    finally:
                        await subscription.delete()
            finally:
                if process.returncode is None:
                    process.send_signal(signal.SIGINT)
                try:
                    await asyncio.wait_for(process.wait(), timeout=10)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()
                    self.fail("Server did not shut down after SIGINT")
            self.assertEqual(process.returncode, 0)


if __name__ == "__main__":
    unittest.main()
