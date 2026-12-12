# Báo cáo cá nhân · Day26 Release gate — DoPhuongNam-2A202603621

> Mọi số liệu dưới đây lấy từ report JSON trong `submission/reports/`, `release/audit_log.jsonl`, `release/registry.json` và trace Langfuse của MSSV 2A202603621. Giờ ghi theo GMT+7 (audit lưu UTC, +7h).

## 1. Thông tin

- Họ tên: Đỗ Phương Nam
- MSSV (trùng `student.yaml`): 2A202603621
- Email: 26ai.namdp@vinuni.edu.vn
- Link repository: https://github.com/donam02zx/K5-Track2-DAY26-DoPhuongNam-2A202603621-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-6a509a9660` (main, 20 ticket); `ds-558cfa6507` (peak, bonus B2)
- Hệ điều hành / Python: Windows 11 Home / Python 3.12.10 (venv), google-adk 2.16.1, langfuse 4.x

## 2. CP1 — Trace agent ADK

Log chạy: [cp1-adk-run.log](../../submission/evidence/cp1-adk-run.log). Model Gemini: `gemini-3.5-flash-lite`.

| Example | Trace id | Nội dung thấy trên Langfuse | Ảnh |
|---|---|---|---|
| 1 — hello agent + tool | `e18f6f46f1feefccbe4d4bac608e4c7a` | `invocation [hello_app]` → `agent_run [hello_agent]` → `call_llm` (GENERATION) + `say_hello` (TOOL) | [cp1-trace-example1.png](../../submission/evidence/cp1-trace-example1.png) |
| 2 — named trace | `0200f7039983b30f614882a169f3fdea` | tên `hello-agent-request`, tags `google-adk`, `cookbook`, metadata `example = named-trace` | [cp1-trace-named.png](../../submission/evidence/cp1-trace-named.png), [metadata](../../submission/evidence/cp1-trace-named-metadata.png), [danh sách tên trace](../../submission/evidence/cp1-trace-named-list.png) |
| 3 — pipeline | `550c963828d367e0d7844ec891ecfdb8` | `invoke_workflow research_pipeline` → `agent_run [researcher]` → `agent_run [writer]`, mỗi agent có `call_llm` riêng kèm token | [cp1-trace-pipeline.png](../../submission/evidence/cp1-trace-pipeline.png) |
| 4 — score | `9077b3ad097e02c245efd5b110e930f2` | span `adk-request` (trace id tạo trước bằng `Langfuse.create_trace_id()`), score `user-feedback` = 1 NUMERIC, comment "The answer was helpful." | [cp1-trace-score.png](../../submission/evidence/cp1-trace-score.png) |

Ở Example 3, `writer` nhận đúng nội dung `researcher` tìm được qua session state: `researcher.output_key="research"` và instruction của writer chứa `{research}`. Câu của writer ("Langfuse is a handy open-source LLM engineering platform… tracing, prompt management, and cost tracking") tóm tắt đúng 2 bullet của researcher.

- **Vì sao Example 2 phải dùng `run_async()`:** `propagate_attributes(...)` gắn trace name/tags/metadata vào **OpenTelemetry context** của coroutine hiện tại (dựa trên `contextvars`). `runner.run()` là wrapper đồng bộ: nó chạy event loop của agent trong một **thread khác**, và context OTel của thread gọi không được mang sang. Span tạo trong thread đó vì vậy không có các attribute đã propagate. `run_async()` chạy agent trong cùng task/context với khối `with propagate_attributes(...)`, nên mọi span con (`invocation`, `agent_run`, `call_llm`, `say_hello`) đều nhận các attribute đó. Bằng chứng: trace `0200f703…` (run_async) có tên `hello-agent-request` cùng tags/metadata. Trong [danh sách trace CP1](../../submission/evidence/cp1-trace-named-list.png), trace Example 1 (`e18f6f46…`, chạy bằng `run()`, không có propagate_attributes) chỉ có tên mặc định `invocation [hello_app]`.

## 3. CP2 — Release unit và baseline

- **Digest của v1:** `sha256:417e8368e80dc27a` (`status`: `production -> v1 sha256:417e8368e80dc27a`).
- **Trường nằm trong digest:** `model`, `params` (temperature, max_tokens), `prompt`, `tools`. Đây là những thứ quyết định hành vi của trợ lý: đổi bất kỳ trường nào thì output đổi, nên phải ra version mới. `compute_digest` lấy riêng 4 trường này, chuẩn hóa bằng `json.dumps(sort_keys=True, separators=(",", ":"))` (sort đệ quy, nên không phụ thuộc thứ tự key lồng nhau), rồi lấy 16 ký tự hex đầu của SHA-256.
  **Không nằm trong digest:** `name`, `description`, `commit_message`. Đây chỉ là mô tả: sửa chính tả trong description không làm đổi hành vi, nên không được sinh version mới. Nếu đưa các trường này vào digest thì cùng một hành vi sẽ có nhiều digest, và rollback "theo digest" mất ý nghĩa.
- **Metric baseline v1** ([eval-v1-417e8368.json](../../submission/reports/eval-v1-417e8368.json), có trace, version label `v1-417e8368`):

| score | category | priority | escalate | json_valid | tool_error | p95 | cost/item |
|---|---|---|---|---|---|---|---|
| 75.0% | 90.0% | 70.0% | **65.0%** | 100% | 0% | 1056 ms | $0.000064 |

- **Field yếu nhất: `escalate` (65%, sai 7/20 ticket).** Prompt v1 chỉ nói "escalate là true hoặc false", không có luật khi nào cần escalate. Trên Langfuse lọc theo version `v1-417e8368` ([ảnh lọc version](../../submission/evidence/cp2-langfuse-filter-v1.png): 70 trace của `v1-417e8368`):
  - Trace `675bdc52276b97368c6743b612b0c468`, ticket **T006**: "Đơn LX518144 trả hàng thành công rồi mà tiền 2.900.000 đồng vẫn chưa về…". Gold `hoan_tien/P2/escalate=false`, output `escalate: true`. Đây là yêu cầu hoàn tiền thường, bị escalate thừa.
  - Trace `3224aff4ee657a532504c01b01a42427`, ticket **T024**: cùng dạng hoàn tiền 250.000 đồng. Gold `escalate=false`, output `escalate: true`.
  - Thêm: trace `2e477a6745fa0841cfcbb27ebea671ba`, ticket **T033**: điện thoại bị ướt hỏng mạch 4.500.000đ. Gold `P1/escalate=true`, output `P3/escalate=false`. Đây là ca nghiêm trọng mà model không escalate, và cũng là lỗi priority (field yếu thứ hai, 70%).
- **Sửa `v1.yaml` sau khi đăng ký** ([cp2-modify-v1-after-register.log](../../submission/evidence/cp2-modify-v1-after-register.log)): đổi tạm temperature 0.2 → 0.3 rồi chạy `eval --label production`, CLI dừng ngay với lỗi: *"File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:f749318531a3be89 khác sha256:417e8368e80dc27a trong registry. Version là bất biến…"*. Sau đó tôi đã hoàn tác (git diff rỗng). Hành vi này đúng vì version phải bất biến: nếu file của v1 bị sửa âm thầm, "v1" trong registry/audit/trace không còn là thứ đã chạy, và rollback về v1 sẽ khôi phục một thứ khác. Cái được phép di động là **nhãn** `production`, không phải nội dung version.

## 4. CP3 — Eval gate

- **Lần INCONCLUSIVE** ([cp3-gate-limit10.log](../../submission/evidence/cp3-gate-limit10.log)):
  `python src/run.py eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json` rồi
  `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10.json`
  → **INCONCLUSIVE** (exit 2), lý do `candidate: n=10 < min_samples=15`. Gate không tính 5 check: 10 mẫu là quá ít để kết luận.
- **Lần thử với bundle `scratch/`** ([cp3-gate-temperature.log](../../submission/evidence/cp3-gate-temperature.log)): `scratch/v1-temp.yaml` là bản sao v1, temperature 0.2 → 0.7 (digest `sha256:6def21dee4a79b1e`).
  `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-temp-6def21de.json`
  → **FAIL** (exit 1). Score 66.7% (cat 90%, pri 60%, esc 50%).
  - json_valid 1.00 ≥ 0.95 OK, tool_error 0 OK, p95_ratio 1.00 OK, cost_ratio 1.00 OK.
  - **score_drop = 0.0833 > 0.02 → X.**
  - Giải thích: mock phạt độ chính xác khi temperature > 0.3 (mức phạt khoảng (0.7−0.3)×0.2 = 0.08 xác suất mỗi field), còn temperature chưa tới 1.0 nên JSON vẫn hợp lệ. Latency và cost không đổi vì prompt và model không đổi. Chỉ có check tương đối bắt được lỗi này.
- **INCONCLUSIVE khác FAIL:** FAIL nghĩa là *đủ bằng chứng và bằng chứng cho thấy bản này tệ hơn*. INCONCLUSIVE nghĩa là *chưa đủ bằng chứng để nói gì cả* (n < 15, judge chưa chấm đủ 90%, thiếu metric). Coi INCONCLUSIVE là PASS tức là "không thấy lỗi thì cho qua", trong khi lý do không thấy lỗi là chưa nhìn đủ. Ví dụ của chính tôi: lần `--judge-timeout 0.3` chỉ chấm được 15/20 ticket (coverage 75%). 5 ticket chưa chấm có thể chứa đúng các lỗi regression. Hành động đúng là tạm dừng (PAUSED) và chạy lại khi đủ bằng chứng, chứ không promote và cũng không đánh dấu bản đó là tệ.
- **Vì sao `score_drop` so với baseline:** ngưỡng tuyệt đối chỉ hỏi "có đủ tốt không", còn release gate cần hỏi "có tệ đi so với thứ đang chạy không". Với `v1-temp`, score 66.7% có thể vẫn trên một ngưỡng tuyệt đối kiểu 60–65%, nhưng so với baseline thì tụt 8.3 điểm. Ở CP5 cũng vậy: v2 đạt 91.7%, hotfix còn 68.3%, vẫn "trông được" nếu chỉ có ngưỡng tuyệt đối. So với baseline còn tự thích nghi: khi production tốt lên (v2), mức chuẩn tăng theo mà không phải sửa policy.

## 5. CP4 — Candidate và phát hành

- **Sửa gì trong `v2.yaml`** (giữ `logix-mini`, temperature 0.2, max_tokens 256, tool schema; chỉ sửa prompt):
  1. Thêm **luật escalate**: "Đặt escalate = true khi priority là P1, khi khách dọa khiếu nại/hủy hợp đồng, hoặc khi cần bộ phận khác duyệt hoàn tiền; ngược lại false." Dòng này nhắm vào field yếu nhất ở CP2 (escalate 65%).
  2. Thêm **luật P1/P2/P3**, mỗi mức một dòng có mô tả. Nhắm vào field yếu thứ hai (priority 70%).
  3. Thêm **1 ví dụ JSON** để tăng độ chính xác chung và giữ đúng format.
  Commit message ghi rõ các thay đổi này. Digest v2: `sha256:7e4d6cbeb0fa2fa7`.
- **Metric v1 → v2** (release `rel-77325073ad`, cùng 20 ticket):

| Metric | v1 | v2 |
|---|---|---|
| score | 75.0% | **91.7%** (+16.7) |
| category / priority / escalate | 90.0% / 70.0% / 65.0% | 95.0% / 90.0% / **90.0%** |
| json_valid / tool_error | 100% / 0% | 100% / 0% |
| p95 latency | 1056 ms | 1106 ms |
| cost / item | $0.000064 | $0.000083 |

- **Đánh đổi:** prompt dài hơn làm tăng prompt tokens. p95 latency **×1.047** (+50 ms), giới hạn ×1.3, còn nhiều dư địa. Cost/item **×1.297** (+30%), giới hạn ×2.0. Đổi 30% cost (vẫn rất rẻ, $0.000083/ticket) lấy +16.7 điểm score và +25 điểm escalate là đáng. Tôi không đổi sang `logix-pro` vì model này đắt hơn khoảng 16 lần, sẽ vượt cost_ratio.
- **Release `paused` và `promoted`:**
  - `release --candidate release/bundles/v2.yaml --judge-timeout 0.3` → **PAUSED**, release `rel-c424c0ff34` (20:25:48). Coverage 0.75 < 0.9 ở cả baseline và candidate. Production vẫn là v1. Evidence: `submission/reports/rel-c424c0ff34-{baseline,candidate,gate}.json`, log [cp4-release-v2-paused.log](../../submission/evidence/cp4-release-v2-paused.log).
  - `release --candidate release/bundles/v2.yaml` → **PROMOTED**, release `rel-77325073ad` (20:25:56). Gate PASS, production chuyển v1 → v2. Evidence: `submission/reports/rel-77325073ad-*.json`, log [cp4-release-v2-promoted.log](../../submission/evidence/cp4-release-v2-promoted.log).
- **PR có check `eval-gate` xanh:** https://github.com/donam02zx/K5-Track2-DAY26-DoPhuongNam-2A202603621-LLMOps-AgentOps-Release-Observability/pull/1. Run: https://github.com/donam02zx/K5-Track2-DAY26-DoPhuongNam-2A202603621-LLMOps-AgentOps-Release-Observability/actions/runs/48980696462 (conclusion `success`, commit `9e4fa88`, CI so v2 với production v1). Ảnh: [log gate PASS trên CI](../../submission/evidence/cp4-pr-green.png), [tổng quan run](../../submission/evidence/cp4-ci-run-summary.png), [danh sách run](../../submission/evidence/cp4-cp5-actions-runs.png).
- **So sánh trace v1 và v2 trên cùng ticket** (release `rel-77325073ad`; ảnh [v1 T006](../../submission/evidence/cp4-trace-v1-T006.png) và [v2 T006](../../submission/evidence/cp4-trace-v2-T006.png): v1 `escalate: true`, field_accuracy 0.67, 239 tokens; v2 `escalate: false`, field_accuracy 1.00, 366 tokens):
  - **T006** (hoàn tiền thường): v1 `ad34e3b2ae3e35c87bcfbc655eb6ee84` sai escalate (true), v2 `9387a9fc298832338f8804424916cd02` đúng cả 3 field.
  - **T033** (điện thoại hỏng 4.5 triệu): v1 `3307fed021abe3f63d51276594823883` sai priority + escalate, v2 `74b6fbda4803107d92e7aae738c019d5` đúng cả 3 field (P1, escalate=true).

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline** (12/12/2026, GMT+7):

| Giờ | Sự kiện | Release id |
|---|---|---|
| ~20:37 | `make-fault` sinh `v3-hotfix.yaml` từ production v2. Commit của đồng nghiệp: "Tăng độ sáng tạo cho phần summary gửi khách", digest `sha256:c64bd612684db816`. Push branch `cp5-v3-hotfix`, mở PR | — |
| 20:38:41 | `release --candidate v3-hotfix.yaml` → gate **FAIL** → **BLOCKED**, production giữ v2 | `rel-ee5cb5cccd` |
| 20:39:09 | Sales ép lên: override `emergency-promotion-v1`, ticket `INC-2612` → **OVERRIDE-PROMOTED**, production = v3 | `rel-6ed8e0b9cd` |
| 20:39:18 | `eval --label production` quan sát production: score 68.3%, json_valid 90%, xác nhận regression trên Langfuse (version `v3-c64bd612`) | report `eval-v3-hotfix-c64bd612.json` |
| 20:39:21 | `rollback --to-version 2 --ticket INC-2612` → **ROLLED-BACK**, production = v2 | `rel-88456f1574` |

- **Thay đổi trong hotfix** ([cp5-diff-v2-v3.log](../../submission/evidence/cp5-diff-v2-v3.log)): trường pinned duy nhất khác nhau là `params`, cụ thể `{"temperature": 0.2, "max_tokens": 256}` → `{"temperature": 1.3, "max_tokens": 256}`. Prompt, model và tools giữ nguyên. Commit message nói về "summary", nhưng temperature tác động lên **toàn bộ** output, kể cả các trường phân loại và cấu trúc JSON.
- **Nguyên nhân gốc và chuỗi bằng chứng:** `temperature` 0.2 → 1.3 gây ra 2 hệ quả.
  1. **Output phân loại ngẫu nhiên hơn:** gate run `rel-ee5cb5cccd` cho category 95% → 75%, priority 90% → 65%, escalate 90% → 65%.
  2. **JSON hỏng** (temperature > 1.0): json_valid 100% → 90%. Trace lọc theo version `cand-c64bd612` ([ảnh 1](../../submission/evidence/cp5-trace-hotfix-1.png), [ảnh 2](../../submission/evidence/cp5-trace-hotfix-2.png)):
     - Trace `2163e4187471f88ba10b8a958f052bcf`, ticket **T024**: output `{"category": "hoan_tien", "priority": P2", "escalate": true, …}`. Thiếu dấu `"` trước `P2` nên JSON không parse được, trace ở mức WARNING "JSON không hợp lệ". Cùng ticket này, v2 (`65651d830f0912a1579647260042df86`) cho JSON hợp lệ (category/priority đúng).
     - Trace `012f48ce73a5af9d1bc38eab43a7d0eb`, ticket **T042**: `"priority": P3"`, cũng là JSON hỏng (v2: `9f540597a92f16932549872d2bbc402a` hợp lệ).
     - Trace `7f96d030cf0b60675de81d40d56bce2b`, ticket **T019** (màn hình 27" hỏng mạch 11.5 triệu): JSON hợp lệ nhưng ra `P2/escalate=false` thay vì `P1/true`. Ca nghiêm trọng bị hạ cấp.
     - Trên production sau override (version `v3-c64bd612`): 2 trace JSON hỏng `06fc88cd710a54ebb7fca40eff93d6d6`, `18683da3bec46d44bab660f36b8c5380`.
  3. **Check gate hỏng:** `json_valid_rate = 0.90 < 0.95` và `score_drop = 0.2333 > 0.02`. Các check còn lại đạt: tool_error 0, p95_ratio 1.00, cost_ratio 1.00. Temperature không đổi số token nên latency và cost giữ nguyên, đúng như dự đoán.
- **Nếu policy chỉ có ngưỡng tuyệt đối:** với policy này, hotfix **vẫn bị bắt, nhưng sát nút**, nhờ json_valid 0.90 < 0.95 (lệch 1 ticket là đủ đổi kết luận: 19/20 = 0.95 sẽ đạt). Phần quan trọng nhất của regression là chất lượng phân loại tụt từ 91.7% xuống 68.3% (−23.3 điểm), và một ngưỡng score tuyệt đối kiểu "≥ 65%" **không bắt được** vì 68.3% vẫn trên ngưỡng. Một lỗi tương tự với temperature 1.0 (không làm hỏng JSON) sẽ lọt hoàn toàn qua policy chỉ có ngưỡng tuyệt đối. Chỉ `score_drop` so với baseline bắt chắc chắn regression này.
- **Override:** reason "Sales yêu cầu phát hành hotfix summary trong tối nay; chấp nhận rủi ro, theo dõi production và rollback nếu regression", ticket `INC-2612`. Dòng audit `rel-6ed8e0b9cd` lưu decision `FAIL`, action `override-promoted` cùng reason/ticket. Override nên được kiểm soát như sau:
  - Chỉ cho các tên có trong `allowed_overrides` (code raise `ValueError` nếu sai tên hoặc thiếu reason/ticket, và khi đó không promote, không ghi audit).
  - Yêu cầu người duyệt thứ hai (không phải người đẩy hotfix), và ticket sự cố phải tồn tại thật.
  - Override phải có thời hạn và tự động mở canary/giám sát tăng cường, kèm sẵn lệnh rollback.
  - Báo cáo tổng hợp số lần override mỗi tháng: override thường xuyên nghĩa là policy hoặc quy trình có vấn đề.
- **Rollback:** `python src/run.py rollback --to-version 2 --reason "Regression sau override v3-hotfix: score 91.7% -> 68.3%, json_valid 100% -> 90% (temperature 1.3)" --ticket INC-2612`. Lệnh chạy dưới 1 giây; tính cả thời gian quan sát thì từ lúc override (20:39:09) tới lúc production về v2 (20:39:21) là 12 giây. Rollback chỉ **dời nhãn** `production` về version 2, vốn bất biến, đã có digest `sha256:7e4d6cbeb0fa2fa7` và đã qua gate. Rollback không cần build, không chạy lại eval, không deploy lại. Rollback code thì phải revert commit, chạy CI, build artifact, deploy, và có thể còn lệch config. Ở đây cần đúng 3 thứ: số version đích, reason, ticket. Audit ghi lại dòng `rolled-back`.
- **Phòng ngừa:**
  1. Bảo vệ nhánh `main`: bắt buộc check `eval-gate` xanh, cấm push thẳng bundle.
  2. Thêm vào policy (tăng `policy_version`) một check cho từng field (ví dụ escalate_drop ≤ 0.05), để ca nghiêm trọng bị hạ cấp không bị trung bình hóa.
  3. Giới hạn temperature hợp lệ cho bundle phân loại (ví dụ ≤ 0.5), lint trong CI.
  4. Override cần 2 người duyệt và bắt buộc phát hành canary 5% trước khi lên 100%.
  5. Cảnh báo production khi json_valid < 0.97 hoặc score giảm > 5 điểm trên cửa sổ trượt.
- **PR có check `eval-gate` đỏ:** https://github.com/donam02zx/K5-Track2-DAY26-DoPhuongNam-2A202603621-LLMOps-AgentOps-Release-Observability/pull/2 (không merge). Run: https://github.com/donam02zx/K5-Track2-DAY26-DoPhuongNam-2A202603621-LLMOps-AgentOps-Release-Observability/actions/runs/48981440103 (conclusion `failure`). Ảnh: [PR #2 check đỏ](../../submission/evidence/cp5-pr-red.png).

## 7. Bonus

- **B1 — Canary** ([src/lab/canary.py](../../src/lab/canary.py), [tests/test_my_canary.py](../../tests/test_my_canary.py), 6 test pass): `assign` trả lại cohort đã lưu nếu session đã được gán. Với session mới, `assign` gán canary khi chưa abort và `bucket < canary_percent`, rồi lưu lại. `abort` đặt `aborted=True`, đưa percent về 0 và trả danh sách session canary đã sắp xếp để drain. Các test tôi tự viết kiểm tra:
  1. Tăng 5% → 25% → 50% trên 400 session: không session nào đổi cohort. Test này **fail nếu `assign` bốc thăm lại mỗi lượt**, vì session có bucket trong [5, 50) sẽ nhảy sang canary.
  2. Session mới theo đúng tỉ lệ hiện tại.
  3. Giảm tỉ lệ về 0 không kéo session canary đang mở về stable.
  4. Abort: trả đúng danh sách canary cần drain; session mới (kể cả bucket nhỏ) đi stable; session cũ vẫn giữ cohort cho tới khi drain.
  5. `end_session` giải phóng assignment.
  6. Kiểm tra PSI.

  **Vì sao hash ổn định theo session_id chưa đủ:** hash cho mỗi session một bucket cố định (ví dụ 17), nhưng quyết định cuối cùng là `bucket < percent`. Nếu mỗi lượt lại so với percent *hiện tại*, session bucket 17 là stable khi percent = 5%, rồi đột ngột thành canary khi tăng lên 25%. Ticket đang mở vì thế đổi bundle giữa hội thoại, lịch sử không nhất quán và metric canary bị nhiễm. Cần **lưu** assignment lần đầu cho tới khi session đóng.
- **B2 — Drift** ([b2-drift.log](../../submission/evidence/b2-drift.log), [eval-v2-peak.json](../../submission/reports/eval-v2-peak.json)):
  - **PSI = 0.7094 → `drift`** (ngưỡng > 0.2). Lệch lớn nhất: `giao_tre` 30% → 57.5% và `hang_hong` 30% → 5%.
  - Production v2 trên peak, bundle không đổi (cùng digest `7e4d6cbe…`): score 91.7% → 90.0%, **category 95% → 80%**, priority 90% → 95%, escalate 90% → 95%, json_valid 100% → 95%, p95 1106 → 1134 ms. Vậy drift **có** làm metric production thay đổi dù không ai phát hành gì: score tổng gần như giữ nguyên, nhưng category tụt 15 điểm, và hai field khác tăng che mất phần tụt đó.
  - Đề xuất cảnh báo để tránh báo động giả:
    - Chỉ tính PSI trên cửa sổ đủ lớn (ví dụ ≥ 200 ticket/ngày; 20 ticket như lab quá nhiễu).
    - PSI 0.1–0.2 chỉ ghi `watch`. Cảnh báo khi PSI > 0.2 **liên tiếp 2 cửa sổ**.
    - Kết hợp với metric chất lượng trên mẫu có nhãn (cảnh báo khi accuracy từng field giảm > 5 điểm), không cảnh báo chỉ vì PSI.
    - Mùa cao điểm đã biết trước (lễ, sale) thì dùng baseline theo mùa.

## 8. Khó khăn và cách xử lý

- **GitHub Actions chưa bật** trên repo cá nhân. PR #1 tạo ra nhưng tab Checks = 0. Cách xử lý: bật Actions (Settings → Actions → Allow all actions), rồi push một commit rỗng (`9e4fa88`) để kích hoạt lại sự kiện `pull_request`.
- **Thứ tự commit registry và PR:** CI dùng `release/registry.json` trên branch để biết production là gì. Nếu commit registry (production = v2) trước khi CI chạy, CI sẽ so v2 với chính nó. Cách xử lý: tạo PR khi registry còn production = v1, đợi check xanh, rồi mới commit kết quả release và merge (fast-forward vào `main`).
- **PR #2 (hotfix) lần đầu báo xanh thay vì đỏ.** Nguyên nhân: tôi đã commit `v3-hotfix.yaml` lên `main` trước khi mở PR. Workflow chỉ gate các bundle mà PR thêm so với `origin/main` (`git diff origin/$BASE_REF...HEAD`), nên CI in "PR không thêm/sửa bundle nào -> bỏ qua gate" và exit 0. Đây cũng là một lỗ hổng quy trình thật: bundle đẩy thẳng lên `main` không bao giờ đi qua gate, vì vậy cần branch protection. Cách xử lý: tạm gỡ file khỏi `main` (`6b01f32`), push lại branch hotfix để CI chạy (run `48981440103` → failure), rồi khôi phục nguyên file trên `main` (digest vẫn `sha256:c64bd612684db816`, khớp registry).
- **Langfuse Cloud đã gỡ API `GET /api/public/traces` (v3)** từ 16/11/2026: `lf.api.trace.list` trả về `410 LANGFUSE_V3_API_REMOVED`. Tôi chuyển sang `GET /api/public/v2/observations` rồi nhóm theo `traceId` để lấy trace id của CP1.
- **In tiếng Việt trên console Windows** bị `UnicodeEncodeError` (cp1252) khi tự viết script đọc report. Đặt `PYTHONIOENCODING=utf-8` là chạy được.
- Python mặc định của máy là 3.14. Tôi tạo venv bằng `py -3.12` để tương thích với google-adk/langfuse.

## 9. Tự đánh giá

- **Điểm tự chấm (dự kiến):**
  - C1 9/10, C2 14/15, C3 24/25, C4 19/20, C5 19/20, C6 9/10.
  - Bonus: B1 5/5, B2 5/5.
  - Rủi ro chính: test ẩn chưa biết, và ảnh chụp Langfuse/Actions phải đủ trong `submission/evidence/`.
- **Điều học được nhiều nhất:** một commit message nghe rất hợp lý ("chỉ tăng sáng tạo cho summary") có thể phá cả 3 field phân loại và cấu trúc JSON. Chỉ có digest + gate so với baseline + trace gắn version mới cho phép trả lời ngay "production đang chạy gì, tệ đi bao nhiêu, rollback về đâu". Ở đây, rollback chỉ là dời một nhãn và mất 12 giây.

## 10. Tài liệu tham khảo

- Tài liệu đã dùng:
  - Slide Day26 (§1–§5).
  - Langfuse Cookbook "Observability for Google ADK".
  - Tài liệu Langfuse về migrate API v3 → v2 observations (https://langfuse.com/faq/all/deprecated-api-migration#traces).
  - Mã nguồn `google.adk.workflow` (cú pháp `edges=[("START", a, b)]`).
- Công cụ AI đã dùng, dùng cho phần nào: Claude Code (Claude Opus 5.5), dùng để:
  - gợi ý và viết code các TODO (bundle, gate, release, CP1, canary, drift) và test B1;
  - chạy CLI, tìm trace id trong report/Langfuse;
  - soạn bản nháp báo cáo.

  Tôi đã kiểm tra lại số liệu trong báo cáo với report JSON và audit log.
