# Hyperfocus for Hermes

**0.2.0 · Hermes Agent 1.1.2 이상 · 공개 Python SDK · 별도 런타임 의존성 없음**

조사, 문서 작성, 브라우저 작업 등에서 요청한 결과를 끝까지 확인하도록 돕는 독립형 플러그인입니다. 사용자가 매번 작업 모드를 정할 필요가 없습니다. 예를 들어 숙소 세 곳을 비교할 때 두 곳만 확인했다면 남은 한 곳을 조사하고, 확인할 수 없는 조건은 미확인으로 남기도록 안내합니다.

## 어떤 도움을 받나요?

| 상황 | 동작 |
|---|---|
| 일반 대화, 하위 에이전트, 예약 작업 | Hermes가 새 시스템 프롬프트를 만들 때 공통 지침을 넣습니다. 예약 작업에는 승인 대기와 중복 발송 방지 안내도 붙습니다. 모델을 사용하지 않는 스크립트 작업은 대상에서 제외됩니다. |
| 긴 대화 | 대화 기록이 24개 메시지 이상인 일반 요청의 시작에 짧은 확인 문구를 추가합니다. |
| 긴 작업, 남은 할 일 | Hermes의 모델 호출 카운터가 6 이상이거나 현재 요청에서 읽은 할 일 목록에 대기·진행 항목이 있으면 기존 모델 요청에 확인 문구를 덧붙입니다. 같은 요청에서 최대 두 번, 호출 간격은 최소 네 번입니다. |
| 파일 편집 뒤 “확인해 볼게요”라고 끝냄 | 같은 요청에서 성공한 `write_file`·`patch`의 경로가 Hermes가 알린 변경 경로와 일치할 때 기본 한 번 이어가도록 요청합니다. 한국어와 영어를 지원합니다. |
| “완료했습니다”라고 답했는데 목록에 미완료 항목이 남음 | 편집 후 검증 기회가 있으면 같은 한도 안에서 확인을 요청합니다. 그 밖에는 최종 답변을 바꾸지 않고 `/hyperfocus status`에 `Completion unverified`와 남은 개수를 표시합니다. |

**한계** · 할 일 목록은 대화에 속합니다. 남은 항목이 모두 현재 요청에 속한다고 단정할 수 없습니다. 모델이 목록을 만들지 않거나 결과가 잘렸으면 미완료 수를 알 수 없습니다. 문구 감지는 오판할 수 있습니다. 파일 변경이 없는 작업은 Hermes가 이미 종료한 턴을 강제로 다시 열 수 없습니다. 여러 턴이 필요한 작업은 사용자가 Hermes의 내장 `/goal`로 시작할 수 있습니다.

## 설치와 교체

설치하려는 프로필마다 아래 절차를 적용합니다. Hermes 기본 프로필은 `~/.hermes`, 이름이 있는 프로필은 일반적으로 `~/.hermes/profiles/<이름>`을 사용합니다. 현재 프로필의 홈을 먼저 확인하세요.

1. 설치 파일 `hyperfocus-0.2.0.zip`을 임시 폴더에 풀고 안에 있는 `hyperfocus` 폴더를 확인합니다.
2. **이미 같은 이름의 플러그인이 있으면** 진행 중인 작업을 끝낸 후 해당 프로필에서 `hermes plugins disable hyperfocus`로 해제합니다. 기존 폴더를 플러그인 검색 경로 밖으로 옮겨 백업합니다. 새 파일과 기존 파일을 섞지 마세요. 두 버전은 같은 이름과 기존 프로필의 `enabled` 상태를 공유합니다.
3. 아래 예시는 기본 프로필을 대상으로 합니다. 압축을 푼 상위 폴더에서 실행합니다. 기존 폴더가 있으면 복사를 중단합니다.

```sh
(
  set -eu
  target="$HOME/.hermes/plugins/hyperfocus"
  hermes plugins validate ./hyperfocus --require-sdk
  mkdir -p "$HOME/.hermes/plugins"
  mkdir "$target"
  cp -R ./hyperfocus/. "$target/"
  hermes -p default plugins enable hyperfocus --no-allow-tool-override
)
```

4. 해당 프로필의 Hermes를 다시 열거나 정상적인 플러그인 재로딩 후 새 세션을 시작합니다. `/hyperfocus status`로 상태를 확인합니다. 예전 설정이 꺼져 있으면 로컬에서 `/hyperfocus on`을 실행하고 새 세션을 엽니다.

특정 프로필에서는 같은 프로필 홈과 CLI의 `-p <이름>`을 맞춰 사용하세요. 비활성화는 `hermes -p default plugins disable hyperfocus`로 할 수 있습니다. 되돌리려면 새 폴더를 검색 경로 밖으로 옮기고 백업한 폴더와 기존 활성 상태를 복원합니다.

## 사용과 설정

- `/hyperfocus` 또는 `/hyperfocus status`는 프로필의 적용 상태, 파일 수정 후 추가 요청 한도, 중간 안내 상태와 현재 대화에서 관찰한 미완료 수를 표시합니다.
- 로컬 Hermes 클라이언트의 `/hyperfocus off`와 `/hyperfocus on`은 해당 프로필 전체에 적용됩니다. 같은 프로세스에서 끄면 진행 중인 추가 확인도 중단합니다. 다른 프로세스는 새 요청에서 상태를 읽습니다. 이미 만들어진 시스템 지침은 프롬프트가 다시 만들어질 때 바뀝니다. 이 명령은 진행 중인 Hermes 작업을 취소하지 않습니다.

설정은 선택 사항입니다. 기존 `config.yaml`의 해당 위치에 필요한 키만 합칩니다.

```yaml
plugins:
  entries:
    hyperfocus:
      settings:
        max_continues_per_message: 1
        mid_turn_reminders: true
```

`max_continues_per_message`는 0~3의 정수입니다. 0은 파일 수정 직후 추가 실행 요청을 끕니다. Hermes 자체 예산이 더 작을 수 있습니다. `mid_turn_reminders: false`는 긴 대화 시작 및 작업 중 안내를 끕니다. 두 옵션을 모두 끄더라도 새 세션의 공통 지침과 상태 확인은 남습니다.

## 권한, 비용과 데이터

- 코드에서 외부 서비스, 별도 모델, 셸을 호출하지 않습니다. 사용자 메시지를 만들어 넣거나 도구 출력을 바꾸지 않습니다. 검사와 승인, 도구 실행은 Hermes가 담당합니다.
- 중간 안내는 Chat Completions, Anthropic Messages, Codex Responses의 식별 가능한 기존 지침 필드에 고정 문구만 덧붙입니다. 인식할 수 없는 형식에서는 생략합니다. 입력 토큰과 캐시 사용량이 달라질 수 있습니다. 같은 턴에서 이어가기 요청은 추가 모델·도구 비용이 발생할 수 있습니다.
- 알려진 자동 실행, 하위 에이전트, 예약 작업, 승인·사용자 응답 대기, 차단과 중단에서는 자동 재촉을 보류합니다. 직접 입력과 자동 입력을 완벽히 구분할 수는 없습니다. OMH, stall-guard, proactive-continuity, auto-goal, aside-way가 활성화됐거나 목록을 읽을 수 없으면 파일 편집 재촉 한도를 0으로 둡니다.
- 공개 SDK가 처리에 필요한 메시지와 도구 결과를 전달합니다. 플러그인은 대화 원문, 도구 출력, 파일 내용을 별도로 저장하거나 기록하지 않습니다. 영구 저장 값은 프로필의 켜짐 상태입니다. 프로세스 메모리에 요청 식별자, 대화 경로 키, 상태·개수와 최근 중단 식별자를 제한적으로 유지합니다. 파일 경로와 중복 확인에 필요한 값은 프로세스 내부의 해시로만 비교합니다. 직전 요청과 경로·문구·시도 횟수가 같으면 중복으로 간주해 재촉을 생략할 수 있습니다. 종료 기록은 30분까지 상태로 조회할 수 있습니다. Hermes와 모델 제공자의 자체 기록 정책은 별도로 적용됩니다.

## 소스 검증과 묶음 만들기

개발 환경에서 Hermes의 `hermes_sdk` 및 해당 의존성, pytest를 사용할 수 있어야 합니다. 실제 Hermes 로더 시험은 `HERMES_PYTHON`을 Hermes 전용 Python 경로로 지정하면 됩니다. macOS 앱 설치 경로도 자동 탐색합니다. 이 인터프리터가 없으면 해당 시험은 건너뜁니다.

```sh
python -m pytest -q
hermes plugins manifest . --check
hermes plugins validate . --require-sdk --install-deps
hermes plugins doctor . --ci
python3 scripts/bundle.py
```

출력은 `dist/hyperfocus-0.2.0.zip`입니다. 실행에 필요한 Python 파일 5개, 매니페스트와 README만 포함합니다. 저장소의 설계 검토안에는 향후 검토할 기능도 포함돼 있습니다. 이 버전은 개발 전용 스킬이나 별도 실행기를 설치하지 않습니다.
