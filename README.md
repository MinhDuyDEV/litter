# litter

Template piggery cho **một outcome mỗi lần**: phanh đặt *trước* khi làm, biên nhận ở cuối. Xem trong
Paseo bằng PigMonitor.

## Vì sao không dùng workroom nữa

workroom nhận spec rồi làm cho hết: frontier của spec chọn việc, brief coi mỗi mục trong spec là
`Decision`, review hỏi "đúng spec chưa", và mỗi finding lại thành việc mới. Vì vậy dây chuyền chỉ biết
**thêm**, tức là đi tối ưu cái dù (xem vhlam.com, bài SLP và bài anti-pattern). litter đổi đúng ba chỗ:

1. **Outcome là lời của bạn**: một hành trình người dùng hoặc một câu hỏi. Spec, ticket, ADR, docs chỉ
   là context và phương án đang thử.
2. **Phanh trước khi làm**: Lead đọc code rồi gửi `plan` gồm lộ trình ngắn nhất, thứ sẽ xoá, số khái
   niệm mới so với ngân sách, và check chứng minh. Chưa có `go` của Supervisor thì không ai được viết code.
3. **Xong là có biên nhận**: `litter verify` ghi lại check đã PASS trên đúng code; `litter recheck` từ
   chối biên nhận nếu code đổi sau đó. Finding chỉ có ba nhãn `fix-now / known / drop`, và chỉ bạn được
   mở issue.

## Luồng

```text
Bạn ⇄ Supervisor (session pi của bạn trong Paseo, gate)
        │  outcome card: Outcome · Why now · Not now · Done check · Budget · Candidate
        └─ Lead ── plan ──▶ Supervisor ── go | rework | hỏi bạn
             ├─ peer  ×≤2  (pi · deepseek 1017 · high, một scope, worktree riêng khi đụng chung file)
             └─ reviewer   (khác họ model với peer, chỉ đọc, chỉ khi plan nêu rủi ro: dữ liệu, auth, đồng thời,
                            migration, contract công khai, hoặc sửa đã hỏng hai lần)
câu hỏi khó / review quan trọng: Supervisor gọi taskforce `advisor` hoặc `dual-lens`
```

| Vai | Harness / model (máy này) | Khi nào |
|---|---|---|
| supervisor | session của bạn | luôn có |
| lead | pi · `cliproxyapi/claude-sonnet-5-5` | một cho mỗi lane: mỗi service mà outcome đổi một lane, tối đa 6; repo một service thì một lane |
| peer | pi · `cliproxyapi/hive-deepseek-v4.1-flash-1017`, thinking `high` | tối đa 2 cùng lúc |
| reviewer | pi · `cliproxyapi/claude-opus-5-5`, thinking `medium` | chỉ khi có rủi ro |

Đổi model trong `templates/litter/manifest.yaml`, rồi chạy lại `./install.sh`. Team đã found thì giữ
nguyên manifest cũ.

Repo cần ít lane hơn, hoặc có tài nguyên phải chạy lần lượt (ví dụ một lock cho e2e nặng), ghi điều đó vào
`AGENTS.md` của repo: luật của project thắng khi nó chặt hơn law (`rules/litter-law.md`, dòng 1).

## Cài

```bash
./install.sh        # selftest → template + law vào ~/.piggery → ~/.local/bin/litter → prompts: → piggery check
piggery restart     # chỉ cần ở lần đầu, khi installer vừa thêm entry vào prompts:
```

Máy đã cài workroom: chạy `sh tools/retire-workroom.sh` thay cho `./install.sh` (gỡ skill và template cũ rồi cài
litter); xem [docs/MIGRATE.md](docs/MIGRATE.md).

Installer chạy lại bao nhiêu lần cũng được. File bị thay được giữ ở `~/.litter/backups/<thời điểm>/`. Nếu
`piggery check` từ chối, `config.yaml` được trả về như cũ.

## Dùng

Mở session pi trong project (trong Paseo) và nói: *"found a litter team: <điều bạn muốn có>"*.
Supervisor sẽ chốt outcome card với bạn trước, rồi mới mở lane.

```bash
litter verify -- pnpm test                    # chạy không qua shell; in "<VERDICT> <receipt>"; exit 0 chỉ khi PASS
litter verify --input .env.local --name e2e -- nx run api:e2e
litter recheck ~/.litter/receipts/<repo>/<…>.json   # REFUSED nếu không PASS, HEAD đã đổi, cây đã đổi, input hoặc log đã đổi
litter delta origin/develop                   # file, dòng docs/tests/code, khái niệm thêm/bớt
litter stats <team>                           # thành viên, mail theo kind, rework và review trên mỗi handback
```

- Verdict có bốn loại: `PASS`, `FAIL`, `BLOCKED` (không chạy được hoặc quá thời gian), `STALE` (code đổi
  trong lúc check chạy).
- Biên nhận gắn với HEAD, mọi thay đổi trên file tracked, mọi file untracked mà git không ignore, và các
  file `--input`. File bị ignore khác, service bên ngoài và dependency thì **không** nằm trong biên nhận:
  nếu check đọc chúng thì khai bằng `--input`.

Khái niệm theo từng repo được khai trong `.litter.json` ở gốc repo (ví dụ, sửa pattern theo repo của bạn):

```json
{"concepts": [
  {"name": "prisma model/enum", "paths": ["prisma/**/*.prisma"], "line": "^\\s*(model|enum)\\s+\\w+"},
  {"name": "web page", "paths": ["apps/**/page.tsx"], "file": true}
]}
```

## Cấu trúc

```text
templates/litter/manifest.yaml     4 vai, routing, timers, limits
templates/litter/prompts/*.md      card: supervisor · lead · peer · reviewer
rules/litter-law.md                16 luật, gắn vào litter/* qua prompts: (kèm general-policy của piggery)
tools/litter.py                    verify · recheck · delta · stats (chỉ dùng stdlib Python)
tools/selftest.sh                  mỗi lời hứa của litter.py một check
tools/retire-workroom.sh           chuyển máy từ workroom sang litter (docs/MIGRATE.md)
install.sh
```

## Giới hạn

- **Chưa chạy với một team thật.** Cổng nghiệm thu là một outcome thật đi trọn từ card tới biên nhận,
  rồi so `litter stats` với lần chạy workroom trên vector-hub: rework 0.29 và review 1.05 trên mỗi
  handback, 216/654 mail không có kind, 58 ack.
- "Chỉ đọc" của reviewer và "chưa có go thì chưa viết code" là luật trong prompt; piggery không thể
  cưỡng chế việc ghi file.
- `stats` đọc thẳng schema nội bộ của `~/.piggery/piggery.db`, nên có thể hỏng khi piggery đổi schema.
- Worker cần `litter` trên PATH.

Nguồn gốc nội dung: [NOTICE.md](NOTICE.md).
