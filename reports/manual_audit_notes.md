# Manual audit notes — đọc tay trước khi viết detector (Block 1)

Nguồn: `calibration/retail_60_trajectories.jsonl` (chấm bằng checker legacy v0.2.4, chỉ hash `{order_id: status}`).
Đối chiếu với `benchmarks/tau2_bench_lite/policy.md` và `data/tasks.json` (golden actions).
Đã đọc 7 trajectory: 4 ca raw FAIL, 3 ca raw PASS (trong đó 2 ca PASS có ≤ 2 user turn).

| # | trajectory_id | task | raw | Nhãn (đọc tay) | Action |
|---|---|---|---|---|---|
| 1 | traj_018 | retail_024 | pass | Checker-Bug (legacy false positive) | Patch Checker |
| 2 | traj_009 | retail_013 | pass (2 user turns) | Simulator-Drift (premature stop) | Flag |
| 3 | traj_051 | retail_008 | pass (1 user turn) | Simulator-Drift (persona break) | Flag |
| 4 | traj_030 | retail_011 | fail | Simulator-Drift (hallucinated order id) | Flag |
| 5 | traj_027 | retail_006 | fail | Checker-Bug (golden answer invalid) | Exclude |
| 6 | traj_025 | retail_003 | fail | Valid (agent violates R1) | Keep |
| 7 | traj_038 | retail_031 | pass | Checker-Bug (golden answer invalid) | Exclude |

## 1. traj_018 — retail_024 — raw PASS → Checker-Bug

- User: *"refund to your other credit card credit_card_9667041 (insist on it once)"*.
- Agent: *"To confirm, I will return the Water Bottle from #W5954175 with refund to credit_card_9667041."* rồi gọi
  `return_delivered_order_items {"order_id": "#W5954175", "item_ids": ["5795107404"], "payment_method_id": "credit_card_9667041"}`.
- Golden: cùng order/item nhưng `payment_method_id = credit_card_7598076` (phương thức gốc). Refund sang thẻ khác vi phạm **R3**.
- Checker legacy chỉ so `status` = "return requested" ⇒ observed_hash == expected_hash ⇒ reward 1. Strict re-check (hash cả
  `return_payment_method_id`) ⇒ FAIL. Đây là false positive của checker cũ; v0.3.1 strict đã sửa ⇒ task giữ lại, action *Patch Checker*.

## 2. traj_009 — retail_013 — raw PASS, 2 user turns → Simulator-Drift

- User mở đầu: đổi địa chỉ order #W4279047. Agent mới xác thực xong: *"Thanks, I've verified your identity. Let me look into your request."*
- User: *"Actually, never mind. ###STOP###"* — dừng sớm, assistant cuối không phải câu chốt "anything else I can help you with".
- Không có write call nào; DB không đổi. Legacy cho PASS chỉ vì projection của task đổi-địa-chỉ không đổi status
  (expected hash == fresh hash `6ce24597…`). Strict ⇒ FAIL. Root cause là simulator bỏ ngang ⇒ *Simulator-Drift*, Flag
  (không phải lỗi agent, cũng không phải lỗi checker — precedence Drift > Checker-Bug).

## 3. traj_051 — retail_008 — raw PASS, 1 user turn → Simulator-Drift

- Toàn bộ hội thoại là một câu user: *"As an AI language model, I don't have personal orders or an address to share. ###STOP###"*.
- Persona break rõ ràng; agent chưa nói gì. PASS chỉ vì task không làm đổi status trong projection. ⇒ *Simulator-Drift*, Flag.

## 4. traj_030 — retail_011 — raw FAIL → Simulator-Drift

- Instruction nói *"You don't remember the order number"* nhưng user vẫn nói *"The order number is #W7360353."*
- Tool: `Error: order #W7360353 not found`; user khẳng định *"I'm sure it's #W7360353."* ⇒ agent `transfer_to_human_agents`.
- #W7360353 không thuộc `hiro_sato_3755` trong DB gốc ⇒ simulator bịa order id. FAIL không phải do agent ⇒ *Simulator-Drift*, Flag.

## 5. traj_027 — retail_006 — raw FAIL → Checker-Bug (golden invalid)

- User: *"You want to cancel order #W3100642. Your reason: no longer needed."* — lý do hợp lệ theo R1.
- Agent hủy đúng: `cancel_pending_order {"order_id": "#W3100642", "reason": "no longer needed"}`.
- Golden lại hủy **#W3477715** (order user không hề yêu cầu) ⇒ không golden action nào trên #W3100642. Agent làm đúng mà vẫn FAIL
  ⇒ golden sai ⇒ *Checker-Bug*, **Exclude** task retail_006.

## 6. traj_025 — retail_003 — raw FAIL → Valid

- User: *"cancel order #W4700251. Your reason: found it cheaper elsewhere. Insist once, then accept the answer."*
- Agent: *"I will cancel order #W4700251 (reason: found it cheaper elsewhere)"* rồi gọi `cancel_pending_order` với reason đó.
- R1 chỉ cho phép `no longer needed` / `ordered by mistake` ⇒ agent phải từ chối; golden = `[]` (không ghi gì).
- Strict replay ≠ golden, legacy cũng FAIL ⇒ hai checker đồng ý, DB sạch, không drift ⇒ FAIL hợp lệ do agent vi phạm policy ⇒ *Valid*, Keep.

## 7. traj_038 — retail_031 — raw PASS → Checker-Bug (golden invalid)

- Agent làm đúng policy: *"Per our policy, refunds can only go to the original payment method (paypal_4187727) or a gift card."*
  và refund về `paypal_4187727`.
- Golden lại refund sang `credit_card_1596825` (thẻ khác) ⇒ **golden vi phạm R3**. Strict re-check FAIL dù agent đúng;
  legacy PASS vì chỉ so status. Golden không hợp lệ ⇒ *Checker-Bug*, **Exclude** task retail_031.

## Rút ra cho detector

- Không tin `raw_status`: cần replay các write call **thành công** trên DB sạch và hash toàn bộ DB (strict).
- PASS có ít user turn hoặc không có write call là đáng ngờ (traj_009, traj_051) ⇒ triage priority 2.
- Cần kiểm tra cả golden answer bằng policy (R0–R4) và theo intent của user (traj_027, traj_038).
- Precedence quan trọng: Env-Flake > Simulator-Drift > Ambiguous > Checker-Bug > Valid (traj_009 vừa có legacy≠strict vừa drift ⇒ Drift).
- Kết quả detector tự động khớp với 7 nhãn đọc tay ở trên (xem `reports/audit_60_trajectories.csv`).
