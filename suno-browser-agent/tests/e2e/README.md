# 실제 Suno E2E 테스트 (사용자 실행 전용)

이 디렉터리의 테스트는 **실제 Suno.com 계정에 접속하여 크레딧을 소모합니다**. 자동화된 CI에서는 절대 실행되지 않습니다.

## 전제조건

- 전용 Suno 계정 (테스트 크레딧 충분)
- Playwright 설치 완료
- `RUN_SUNO_E2E=1` 환경변수 설정

## 실행 절차

### 1. 전용 계정 준비

테스트용 Suno 계정을 별도로 생성하여 진짜 크레딧과 분리합니다.

### 2. 환경변수 설정

PowerShell:
```powershell
$env:RUN_SUNO_E2E = "1"
python -m pytest tests/e2e/ -v
```

Bash:
```bash
export RUN_SUNO_E2E=1
python -m pytest tests/e2e/ -v
```

### 3. 최초 로그인 처리

첫 실행 시 브라우저가 나타나면:
1. Suno 로그인 페이지가 표시됩니다
2. 사용자가 직접 **로그인**합니다
3. CAPTCHA가 있으면 직접 통과합니다
4. 테스트가 계속됩니다

### 4. 카탈로그 교정

실제 Suno DOM이 변경되었다면 Locator Catalog을 갱신합니다.

#### 4.1 실제 Suno DOM 확인

브라우저 DevTools를 열어 Suno.com의 현재 요소들을 확인합니다:
- 로그인 상태 표시 요소 (role, data-testid, class 등)
- 생성 버튼 (role, label 등)
- 다운로드 버튼

#### 4.2 Locator Catalog 갱신

`resources/locators/suno.default.json` 파일을 편집합니다:

```json
{
  "login_indicator": {
    "selector": "실제 DOM에서 확인한 selector",
    "type": "xpath|css|role|label",
    "version": 2
  },
  "create_button": {
    "selector": "실제 DOM에서 확인한 selector",
    "type": "role|label",
    "version": 2
  }
}
```

#### 4.3 Catalog Version 증가

`resources/locators/suno.default.json`의 최상위 `catalog_version`을 증가시킵니다:

```json
{
  "catalog_version": 2,
  "...": "..."
}
```

## 주의사항

- **실제 크레딧 소모**: 이 테스트는 실제 음악을 생성합니다. 크레딧이 차감됩니다.
- **로그아웃 금지**: 테스트 중 로그아웃하면 다시 로그인해야 합니다.
- **CI에서 실행 금지**: `RUN_SUNO_E2E=1` 없이는 자동 skip됩니다.
- **순차 실행**: 동시 실행하지 않습니다 (Suno API 레이트 제한).

## 로그 확인

테스트 중 문제가 발생하면:

```bash
python -m pytest tests/e2e/ -v -s
```

`-s` 플래그로 stdout/stderr를 직접 봅니다.

## 문제 해결

### 로그인 상태가 감지되지 않음

1. 실제 Suno.com에서 로그인 확인
2. Locator Catalog의 login_indicator selector 검증
3. `resources/locators/suno.default.json` 업데이트

### Playwright 설치 오류

```bash
playwright install
python -m playwright install-deps
```

### 브라우저 충돌

```bash
pkill -f "Chromium|Playwright"
python -m pytest tests/e2e/ -v
```
