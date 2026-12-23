---
name: e2e-verify
description: >-
  Main session, after heads report: forks a tester to verify the integrated feature locally
  against acceptance criteria. Pass brief path as arguments.
context: fork
agent: tester
---

# End-to-End Verify

Prove the integrated feature works locally against acceptance criteria. Never run against production; never fix code. Input: `$ARGUMENTS` (brief path).

## 1. Plan checks
Map each AC from the brief to checks (main flow, >=1 error/edge flow per AC, 1 nearby regression):
```
AC<n> <criterion> | Steps: <...> | Expected: <...> | How: curl|browser|adb|script|suite
```

## 2. Run locally
Start services per repo docs (`docker compose up -d --build`, `uvicorn`, `npm run dev`, `./gradlew installDebug`, etc.) using local/test data and project venv. Track every background process. Stop and report if a prod-only secret/service blocks verification.

## 3. Execute
- **API:** `curl` endpoints; verify status, contract shape, and error cases.
- **Web UI:** browser tool or Playwright; walk flows, check console errors, capture screenshots.
- **Android:** `adb` launch, `screencap`, `logcat` crash check.
- **Data/jobs:** run job, verify row counts/outputs.
- **Suites:** run full test suite and build for every touched repo.

## 4. Clean up
Stop all started processes (`docker compose down`, kill servers). Never delete volumes/data without asking.

## 5. Output
```
## End-to-end result: PASS | FAIL | PARTIAL
| AC | Check | Result | Evidence |
|---|---|---|---|
| AC1 | <check> | pass/fail | <cmd + output excerpt or screenshot> |
Suites: <repo -> cmd -> result>
Not tested: <what + why>
Failures: <expected vs actual, defect class, likely owner>
```
