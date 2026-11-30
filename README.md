# opcua-server

HYSYS 공정 데이터를 바탕으로 112개 값을 생성하는 OPC UA 테스트 서버입니다.
Python만으로 실행되며 GUI, Omniverse, GPU, 원본 Excel 파일이 필요하지 않습니다.
기존 서버와 같은 NodeId, 단위, 계산 관계를 유지합니다.

## 다른 VM에서 시작하기

Python 3.10 이상과 `venv`, Git이 필요합니다. Ubuntu 24.04 / Python 3.12에서 검증했습니다.
Ubuntu/Debian에 도구가 없다면 먼저 설치합니다.

```bash
sudo apt-get update
sudo apt-get install -y git python3 python3-venv
```

저장소가 비공개인 동안에는 접근 권한이 있는 GitHub 계정으로 인증해야 합니다.
GitHub CLI를 사용한다면 `gh auth login` 후 `gh auth setup-git`을 실행하거나,
Git에 등록한 SSH 키로 clone할 수 있습니다. 토큰을 URL에 넣지 마세요.

```bash
git clone https://github.com/ljw-8888/opcua-server.git
cd opcua-server
./run.sh
```

첫 실행 시 `.venv`를 만들고 의존성을 설치합니다. 이때 패키지 다운로드를 위한
인터넷 연결이 필요합니다. 이후에는 설치된 환경으로 바로 실행합니다.
기본 접속 주소는 `opc.tcp://127.0.0.1:4840/hd/`이며 `Ctrl+C`로 종료합니다.

다른 PC에서 접속하려면 서버 VM에 실제로 할당된 내부 IPv4 주소를 지정하세요.
아래 IP는 예시이므로 자신의 VM 주소로 바꿉니다.

```bash
./run.sh --host 192.168.10.100
```

클라이언트 접속 주소: `opc.tcp://192.168.10.100:4840/hd/`.
VM 방화벽과 클라우드 보안 그룹에서 필요한 클라이언트의 TCP 4840 접근을 허용해야 합니다.

## 옵션

| 옵션 | 기본값 | 설명 |
| --- | --- | --- |
| `--host` | `127.0.0.1` | 바인딩할 로컬/내부 IPv4 주소 |
| `--port` | `4840` | TCP 포트, 1024–65535 |
| `--interval` | `1.0` | 갱신 주기(초), 0.2–3600 |
| `--variation` | `5.0` | 기준값 변동 폭(%), 0–30 |

```bash
./run.sh --host 192.168.10.100 --port 4841 --interval 0.5 --variation 3
```

지정한 IP가 VM에 없거나 포트가 이미 사용 중이면 시작이 실패합니다.
`--variation 0`이면 독립 값은 기준값으로 유지되고 파생 값은 계산식으로 산출됩니다.
작은 기준값에도 변동을 주기 위해 변동 폭은 `max(abs(기준값), 1) × variation / 100`으로 계산합니다.

의존성을 다시 설치하거나 갱신하려면 `./setup.sh`을 실행하세요.
다른 Python을 사용하려면 최초 설치 시 `PYTHON=python3.12 ./setup.sh`처럼 지정할 수 있습니다.

## 클라이언트 연결

| 항목 | 값 |
| --- | --- |
| 서버 이름 | `HD OPC UA Internal Test` |
| Security Policy / Mode | `None` / `None` |
| 사용자 인증 | `Anonymous` |
| Namespace URI | `urn:hd:opcua:test:v1` |
| Browse 경로 | `Objects → Telemetry` |
| 예시 NodeId | `ns=2;s=Stream/1/Temperature` |
| 하트비트 NodeId | `ns=2;s=System/Heartbeat` |

클라이언트 코드에서는 Namespace URI로 인덱스를 조회하세요.
이 서버에서는 기본적으로 `ns=2`지만 다른 서버에서도 같은 값이라고 가정하면 안 됩니다.
112개 측정값은 읽기 전용 `Double`, 별도 하트비트는 `UInt64`입니다.
각 측정값의 `Unit` 속성에 단위가 있으며, 값과 함께 UTC `SourceTimestamp`가 갱신됩니다.
하트비트는 갱신마다 증가하며 서버를 재시작하면 초기화됩니다.

이 서버는 **암호화·사용자 인증이 없는 내부 테스트용**입니다.
인터넷에 포트를 공개하지 말고 신뢰하는 내부망에서만 사용하세요.

## 데이터와 포함 파일

`data.json`에는 `Process data from HYSYS_R01.xlsx`에서 추출한 112개 태그의
기준값, 단위, 식별자, 출처 셀이 들어 있습니다. 실행에 원본 Excel 파일은 필요하지 않습니다.
온도, 압력, 질량/체적 유량, 밀도, 기상/액상 비율, 유속, 탱크 수위 등을 생성합니다.
액상 비율, 유속, 수위(m)는 관련 값으로부터 계산합니다. 실제 센서 측정값은 아닙니다.
데이터를 수정할 때는 식별자를 고유하게 유지하고 파생 계산에 쓰는 관련 태그도 함께 유지하세요.

| 파일 | 용도 |
| --- | --- |
| `sender.py` | CLI 실행 진입점 |
| `telemetry.py` | OPC UA 서버, 값 생성, 입력 검증 |
| `data.json` | 112개 테스트 태그 |
| `requirements.txt` | 실행 의존성 (`asyncua==2.1.0`) |
| `setup.sh`, `run.sh` | 환경 설치와 실행 |
| `tests/test_server.py` | 입력 검증, 계산 관계, 실제 OPC UA 통신 테스트 |

가상환경, 로그, PID 파일, 캐시, 인증 정보는 Git에 포함하지 않습니다.
서버에서 사용하지 않는 수신 클라이언트와 Excel 저장 코드를 제외했습니다.

## 백그라운드 실행

먼저 `./setup.sh`으로 설치를 완료한 뒤 실행합니다.

```bash
nohup ./run.sh --host 192.168.10.100 > sender.log 2>&1 &
echo $! > sender.pid
tail -f sender.log
```

종료하려면 같은 폴더에서 `kill "$(cat sender.pid)"`를 실행합니다.
PID 파일은 서버 종료 뒤 제거하세요. 이 방식은 VM 재부팅 시 자동 시작되지 않습니다.

## 테스트

```bash
./setup.sh
.venv/bin/python -m unittest discover -s tests -v
```

테스트는 임시 로컬 포트에 별도 서버를 띄워 112개 값, 단위, 읽기 전용 속성,
타임스탬프, 하트비트 증가와 구독 알림을 확인한 뒤 종료합니다.
