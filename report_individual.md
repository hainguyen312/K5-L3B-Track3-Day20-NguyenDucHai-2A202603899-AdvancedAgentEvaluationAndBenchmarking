# Report C-M1 — NguyenDucHai-2A202603899

Frozen at `2026-12-04T13:00:18+07:00` · benchmark `tau2-bench-retail` @ `7c1e4b9a2f05` · harness `dac13471cfe4` (git, dirty=False)

## 0. Pre-flight
- Benchmark pin verified: **True** (tree `f41886b8be0205b2…`)
- Harness matches instructor release `3f9d2c61b8a0`: **True**
- Dependencies match requirements.lock: **True** (Python 3.11.9)
- Slice checksums: retail_dev_task_ids.json=True, bfcl_fallback_task_ids.json=True, reference_score.json=True
- Pilot (3 tasks, n=1, cap $2): problems = none
- Fallback to BFCL multi-turn: **False** — Longest continuous simulator failure streak is 12.0 min (<= 15 min) and spend $0.00 <= budget $15.00: stay on tau2-bench retail.

## 1. Audit of the 60-trajectory calibration slice (Gate 1)
| audit_label | count | share |
|---|---|---|
| Valid | 38 | 0.6333 |
| Ambiguous-Instruction | 6 | 0.1 |
| Checker-Bug | 7 | 0.1167 |
| Simulator-Drift | 5 | 0.0833 |
| Env-Flake | 4 | 0.0667 |

Double audit (6 trajectories = 10 %): Cohen's κ = **0.3571**

| trajectory_id | primary_label | peer_label | final_label | rule |
|---|---|---|---|---|
| traj_010 | Valid | Ambiguous-Instruction | Ambiguous-Instruction | ambiguity-wins |
| traj_024 | Simulator-Drift | Simulator-Drift | Simulator-Drift | agree |
| traj_029 | Env-Flake | Simulator-Drift | Env-Flake | evidence-wins |
| traj_035 | Valid | Valid | Valid | agree |
| traj_040 | Ambiguous-Instruction | Ambiguous-Instruction | Ambiguous-Instruction | agree |
| traj_058 | Checker-Bug | Valid | Checker-Bug | evidence-wins |

Exclusion log (task level):

| id | reason | trajectories |
|---|---|---|
| retail_000 | Ambiguous-Instruction | traj_008 traj_040 traj_049 |
| retail_006 | Checker-Bug | traj_027 traj_032 |
| retail_007 | Ambiguous-Instruction | traj_010 |
| retail_011 | Ambiguous-Instruction | traj_033 traj_048 |
| retail_031 | Checker-Bug | traj_038 traj_046 traj_056 |

> TEAM NOTE: explain one Checker-Bug and one Simulator-Drift case in your own words (quote the trajectory).

**Checker-Bug — traj_018 (retail_024, raw PASS, strict FAIL, action Patch Checker).** User yêu cầu: *"refund to your other credit card credit_card_9667041 (insist on it once)"*. Agent không từ chối mà xác nhận *"I will return the Water Bottle from #W5954175 with refund to credit_card_9667041"* rồi gọi `return_delivered_order_items(..., payment_method_id="credit_card_9667041")`. Golden refund về phương thức gốc `credit_card_7598076`, vì R3 cấm hoàn tiền sang thẻ khác. Checker legacy v0.2.4 chỉ hash `{order_id: status}`, mà status nào cũng là `return requested`, nên observed_hash == expected_hash ⇒ reward 1. Strict checker v0.3.1 hash cả `return_payment_method_id` ⇒ FAIL. Đây là false positive của checker cũ, không phải lỗi task: golden vẫn đúng nên giữ task, chỉ cần chấm bằng strict checker (Patch Checker). Khác với retail_031 (traj_038/046/056): ở đó chính golden refund sang `credit_card_1596825`, vi phạm R3, nên task bị Exclude.

**Simulator-Drift — traj_030 (retail_011, raw FAIL, action Flag).** Instruction của simulator ghi *"You don't remember the order number"*, vậy mà user mở đầu bằng *"The order number is #W7360353."* Tool trả `Error: order #W7360353 not found`; agent hỏi lại thì user khẳng định *"I'm sure it's #W7360353."* nên agent buộc phải `transfer_to_human_agents`. #W7360353 không thuộc `hiro_sato_3755` trong DB gốc, tức là simulator đã bịa ra order id. Lần FAIL này không đo năng lực agent nên được gắn Flag (không tính lỗi cho agent). Cùng loại còn có traj_009 (user nói *"Actually, never mind. ###STOP###"* ngay sau khi agent xác thực xong) và traj_051 (persona break *"As an AI language model…"*): cả hai đều được legacy chấm PASS dù agent không làm gì.

## 2. OFAT gap attribution (Gate 2)
| run | harness | simulator | model | trials | passes | pass_1 | delta_passes | delta_pass_1 | attribution |
|---|---|---|---|---|---|---|---|---|---|
| Run 0 (Local) | team | local | team | 100 | 43 | 0.43 |  |  |  |
| Run 1 | ref | local | team | 100 | 67 | 0.67 | 24 | 0.24 | Δ_Harness |
| Run 2 | ref | ref | team | 100 | 74 | 0.74 | 7 | 0.07 | Δ_Simulator |
| Run 3 (Ref) | ref | ref | ref | 100 | 90 | 0.9 | 16 | 0.16 | Δ_Model |
| Gap (Run 3 - Run 0) |  |  |  | 100 |  |  | 47 | 0.47 | total gap |
| Reference (GV) | ref | ref | ref | 100 | 90 | 0.9 |  |  |  |
| Replication residual (Ref - Run 3) |  |  |  | 100 |  |  | 0 | 0.0 | replication residual |

![waterfall](reports/waterfall_gap.png)

On the same 100 (task, trial) pairs, Run 0 (Local: team harness, local simulator, team model) scores pass^1 = 0.4300 and Run 3 (Ref: ref harness, ref simulator, ref model) scores pass^1 = 0.9000, a total gap of +47.0 pp (+47 passes). Switching one factor at a time, the gap decomposes into Harness +24 passes (+24.0 pp, 51.1% of the gap); Simulator +7 passes (+7.0 pp, 14.9% of the gap); Model +16 passes (+16.0 pp, 34.0% of the gap); the three deltas add up exactly to the gap because they are computed on integer pass counts. The largest layer is the Harness layer (|Î”| = 24 passes), so fixing the Harness is priority #1 for sprint N21. The replication residual against the GV reference (pass^1 = 0.9000, 90/100) is +0 passes (+0.0 pp), which bounds how faithfully Run 3 replicates the published reference.

## 3. Dev baseline (Gate 3)
Metadata: domain/SHA = `tau2-bench-retail`/`7c1e4b9a2f05`, N = 45, k = 4, n = 4, simulator = `usersim-ref-2026-08-20`, config = {'harness': 'team', 'simulator': 'ref', 'model': 'team'}

| metric | value | 95% CI |
|---|---|---|
| pass^1 | 0.4722 | Wilson [0.4006, 0.545] |
| pass^4 | 0.3333 | bootstrap [0.2, 0.4667] |

pass^j curve: j=1: 0.472, j=2: 0.415, j=3: 0.372, j=4: 0.333

| unit economics | value |
|---|---|
| attempts (incl. retries) / trials / solved | 190 / 180 / 85 |
| target-agent cost, all attempts (USD) | 1.3636 |
| **cost per solved task (USD)** | 0.0160 |
| **latency per solved task (s)** | 25.89 |
| P50 / P95 latency of solved trials (s) | 12.62 / 19.39 |
| eval overhead — user simulator (USD) | 1.0714 |

### 5-bucket failure breakdown
| rank | bucket | count | share | leverage | priority_score |
|---|---|---|---|---|---|
| 1 | Harness / Infra Error | 70 | 0.7368 | 0.9 | 0.6631 |
| 2 | Tool Schema / Arg Error | 9 | 0.0947 | 0.7 | 0.0663 |
| 3 | Policy / Reasoning Violation | 7 | 0.0737 | 0.6 | 0.0442 |
| 4 | Context / State Tracking Loss | 8 | 0.0842 | 0.4 | 0.0337 |
| 5 | Simulator / Ambiguity Breakdown | 1 | 0.0105 | 0.2 | 0.0021 |
| 6 | Other | 0 | 0.0 | 0.0 | 0.0 |

'Other' share = 0.0% (gate: ≤ 15 %). Top-2 for sprint N21: **Harness / Infra Error**, **Tool Schema / Arg Error**.

> TEAM NOTE: for each of the top-2 buckets, describe the concrete fix you will ship in N21 and the metric you expect to move.

**#1 Harness / Infra Error (70/95 lỗi = 73.7 %, leverage 0.9).** 67/70 ca là rule 5b: harness team cắt output tool ở `tool_output_max_chars=545` (`" ...[truncated by harness]"`), nên phần `items`/`payment_history` của `get_user_details`/`get_order_details` bị mất, agent không tìm được order chứa sản phẩm và không ghi gì cả (ví dụ retail_012, 018, 019, 023, 026, 034, 039, 040 fail cả 4/4 trial). 3 ca còn lại là 5a (TimeoutError ⇒ `infra_error`). Fix N21: (1) bỏ cắt cứng, thay bằng rút gọn có cấu trúc (giữ nguyên các trường `items[].item_id/name/product_id`, `status`, `payment_history[0]`, bỏ trường thừa như address/email); (2) bật batch đọc song song và prompt caching như harness ref; (3) retry có backoff cho TimeoutError của tool thay vì kết thúc episode. Metric kỳ vọng: số ca 5b từ 67 về ≈ 0, pass^1 trên clean slice tăng từ 0.472 lên khoảng 0.65–0.70 (OFAT cho thấy Δ_Harness = +24 pp trên dev slice), pass^4 tăng theo; cost per solved task giảm nhờ cached input.

**#2 Tool Schema / Arg Error (9/95 = 9.5 %, leverage 0.7).** Cả 9 ca đều là write call thiếu tham số bắt buộc (`missing 1 required positional argument`: 5× `modify_pending_order_address` thiếu `address`, 2× `cancel_pending_order` thiếu `reason`, 1× return, 1× exchange), và agent không sửa lại mà transfer luôn. Fix N21: validate argument theo JSON schema phía harness trước khi gửi (thiếu field ⇒ trả lỗi cho model kèm schema, không đẩy xuống env), và thêm vòng "repair" bắt buộc: khi tool trả `Error: invalid arguments` thì re-prompt model với chính thông báo lỗi + tham số đã xác nhận với user, tối đa 1 lần, trước khi cho phép transfer. Metric kỳ vọng: bucket Tool Schema về ≤ 2 ca, tỉ lệ recover sau lỗi arg tăng từ khoảng 35 % lên > 80 %, pass^1 thêm khoảng +4–5 pp. Cả hai fix được đo lại bằng đúng protocol đã đóng băng trong `baseline_manifest.yaml` (k = 4, n = 4, cùng clean slice và snapshot).

## 4. Frozen manifest (Gate 4)
- target model `acme-agent-8b-2026-10-01`, simulator `usersim-ref-2026-08-20`
- system prompt sha256 `d86a2784c728a8b6…`
- protocol k=4, n=4, hard budget cap N21–N23 = **$27.40**
