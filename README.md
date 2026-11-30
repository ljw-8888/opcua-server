# opcua-server

112개 테스트 값을 OPC UA로 제공하는 서버. 기본 갱신 주기는 1초.

## 설치 및 실행

Python 3.10 이상 필요. Ubuntu 기준:

```bash
sudo apt-get update
sudo apt-get install -y git python3 python3-venv

git clone https://github.com/ljw-8888/opcua-server.git
cd opcua-server
```

비공개 저장소이므로 clone 전에 GitHub 인증이 필요하다.

서버의 내부 IP를 확인한다.

```bash
hostname -I
```

아래 `192.168.10.100`을 서버에 할당된 내부 IP로 바꿔 실행한다.

```bash
./run.sh --host 192.168.10.100
```

첫 실행 시 `.venv`와 의존성을 자동 설치한다. 종료는 `Ctrl+C`.

## 다른 PC에서 접속

다른 PC에서 OPC UA 클라이언트를 실행한다. 직접 만든 OPC UA 수신 프로그램(receiver)을 사용해도 된다.
클라이언트의 Endpoint URL(서버 주소)에 다음 주소를 입력한다.

```text
opc.tcp://192.168.10.100:4840/hd/
```

서버 방화벽과 VM 보안 그룹에서 클라이언트의 TCP 4840 접근을 허용해야 한다.

| 연결 설정 | 값 |
| --- | --- |
| Security Policy / Mode | `None` / `None` |
| 사용자 인증 | `Anonymous` |
| Namespace URI | `urn:hd:opcua:test:v1` |
| Browse 경로 | `Objects → Telemetry` |
| 온도 NodeId | `ns=2;s=Stream/1/Temperature` |
| 하트비트 NodeId | `ns=2;s=System/Heartbeat` |

연결 후 `Objects → Telemetry`에서 필요한 태그를 선택해 값을 읽거나 구독한다.

인증과 암호화가 없는 내부망 테스트용 서버다.

## 실행 옵션

| 옵션 | 설명 |
| --- | --- |
| `--host` | 서버에 할당된 내부 IPv4. 생략하면 `127.0.0.1`에서만 접속 가능 |
| `--port` | TCP 포트. 기본 `4840`, 범위 1024–65535 |
| `--interval` | 갱신 주기(초). 기본 `1.0`, 범위 0.2–3600 |
| `--variation` | 기준값 변동 폭(%). 기본 `5.0`, 범위 0–30 |

```bash
./run.sh --host 192.168.10.100 --port 4841 --interval 0.5
```

`--variation 0`은 기준값을 유지한다. 파생 값은 관련 태그로 계산한다.
의존성을 다시 설치하려면 `./setup.sh`을 실행한다.

## 데이터

`data.json`에서 태그별 기준값과 단위를 수정할 수 있다.
온도, 압력, 유량, 밀도, 유속, 기상·액상 비율, 수위를 생성한다.
112개 값은 읽기 전용 `Double`, 하트비트는 `UInt64`다.
하트비트는 갱신마다 증가하고 재시작하면 초기화된다.
단위는 각 태그의 `Unit` 속성에서 읽을 수 있다.

## 백그라운드 실행

```bash
./setup.sh
nohup ./run.sh --host 192.168.10.100 > sender.log 2>&1 &
echo $! > sender.pid
```

로그 확인: `tail -f sender.log`

종료: `kill "$(cat sender.pid)"`

VM 재부팅 후에는 다시 실행해야 한다.

## 테스트

```bash
./setup.sh
.venv/bin/python -m unittest discover -s tests -v
```
