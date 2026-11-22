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
3. **Xong là có biên nhận**: `litter verify` ghi lại check đã PASS trên đúng code và loại bằng chứng của
   nó (`test`, `runtime`, `analysis`); `litter recheck --head <commit>` từ chối biên nhận không chạy trên
   đúng commit được giao. Hành trình chỉ được báo là chạy khi có biên nhận `runtime` (hoặc bạn tự đi thử).
   Finding chỉ có ba nhãn `fix-now / known / drop`, và chỉ bạn được mở issue.

## Luồng

```text
Bạn ⇄ Supervisor (session pi của bạn trong Paseo, gate)
        │  outcome card: Outcome · Why now · Not now · Done check · Budget · Candidate · Unknowns · Granted
        └─ Lead ── plan ──▶ Supervisor ── go | rework | hỏi bạn
             │   └─ note khi đổi hướng ──▶ Supervisor ghi vào journal (~/.litter/journal/<repo>.md)
             ├─ peer  ×≤2  (làm cùng Lead, một scope, worktree riêng khi đụng chung file)
             └─ reviewer   (context mới, không phải người viết, chỉ đọc, chỉ khi plan nêu rủi ro: dữ liệu, auth, đồng thời,
                            migration, contract công khai, hoặc sửa đã hỏng hai lần)
câu hỏi khó / review quan trọng: Supervisor gọi taskforce `advisor` hoặc `dual-lens`
```

| Vai | Harness / model (máy này) | Khi nào |
|---|---|---|
| supervisor | session của bạn | luôn có |
| lead | pi · `cliproxyapi/claude-sonnet-5-5` | một cho mỗi lane: mỗi service mà outcome đổi một lane, tối đa 6; repo một service thì một lane |
| peer | pi · `cliproxyapi/claude-sonnet-5-5`, thinking `medium` | tối đa 2 cùng lúc |
| reviewer | pi · `cliproxyapi/claude-opus-5-5`, thinking `medium` | chỉ khi có rủi ro |

Model của từng vai nằm trong `roles:` của `~/.piggery/config.yaml` (`"litter/lead"`, `"litter/peer"`,
`"litter/reviewer"`), không nằm trong manifest. `./install.sh` chỉ ghi entry nào còn thiếu, nên muốn đổi
model thì sửa thẳng ở đó rồi `piggery restart` (daemon đọc `roles:` một lần lúc khởi động); worker đang
chạy thì `piggery model <worker>`. Từ piggery v0.13, `piggery reload <worker>` khởi động lại một worker
trong session của nó với prompts và model đọc lại từ config (trừ model đặt tay bằng `piggery model`),
nên sau `./install.sh` không cần restart cả daemon chỉ để worker đang chạy đọc law mới.

Repo cần ít lane hơn, hoặc có tài nguyên phải chạy lần lượt (ví dụ một lock cho e2e nặng), ghi điều đó vào
`AGENTS.md` của repo: luật của project thắng khi nó chặt hơn law (`rules/litter-law.md`, dòng 1).

## Cài

Cần piggery v0.11 trở lên (`roles:` trong `config.yaml`, timer `working_for` và `every`); bản cũ hơn thì
installer dừng trước khi chép gì: chạy `piggery update` rồi `piggery setup --outdated` trước.

```bash
./install.sh        # selftest → template + law vào ~/.piggery → ~/.local/bin/litter → prompts: + roles: → piggery check
piggery restart     # khi installer vừa thêm entry vào prompts: hoặc roles:
```

Máy đã cài workroom: chạy `sh tools/retire-workroom.sh` thay cho `./install.sh` (gỡ skill và template cũ rồi cài
litter); xem [docs/MIGRATE.md](docs/MIGRATE.md).

Installer chạy lại bao nhiêu lần cũng được. File bị thay được giữ ở `~/.litter/backups/<thời điểm>/`. Nếu
`piggery check` từ chối, `config.yaml` được trả về như cũ.

## Dùng

Mở session pi trong project (trong Paseo) và nói: *"found a litter team: <điều bạn muốn có>"*.
Supervisor sẽ chốt outcome card với bạn trước, rồi mới mở lane. Nó ghi journal ở
`~/.litter/journal/<repo>.md`, mỗi repo một file dù mở bao nhiêu team ở đó (kể cả team `-2`), heading ghi
ngày và tên team (plan, go, note, ask và câu trả lời, việc đang chờ bạn); khi bạn quay lại
sau một lúc vắng, nó báo cáo từ đó.

```bash
litter verify -- pnpm test                    # chạy không qua shell; in "<VERDICT> <receipt>"; exit 0 chỉ khi PASS
litter verify --input .env.local --name e2e -- nx run api:e2e
litter verify --kind runtime --artifact out/journey.png --unverified 'chưa thử Safari' -- node e2e/journey.mjs
litter recheck ~/.litter/receipts/<repo>/<…>.json   # REFUSED nếu không PASS, HEAD đã đổi, cây đã đổi, input, log hoặc artifact đã đổi
litter recheck <receipt> --head <commit>      # khi nghiệm thu: REFUSED nếu check không chạy trên đúng commit đó với cây sạch
litter delta origin/develop                   # file, dòng docs/tests/code, marker TEMPORARY:, khái niệm thêm/bớt
litter stats <team>                           # thành viên (handback gửi, rework nhận, theo model), mail theo kind, tỉ lệ trên mỗi handback
```

- Verdict có bốn loại: `PASS`, `FAIL`, `BLOCKED` (không chạy được, quá thời gian, hoặc không để lại
  artifact đã hứa), `STALE` (code đổi trong lúc check chạy).
- `--kind` nói biên nhận chứng minh gì: `test` (mặc định, một bộ test), `runtime` (check lái hành trình trên
  bản build đang chạy), `analysis` (đọc hoặc đo). Suite xanh không phải hành trình chạy. `--unverified`
  ghi phần check không chạm tới; `recheck` in lại cả hai.
- `--artifact` (screenshot, trace) được chép vào cạnh biên nhận và băm, nên lần chạy sau ghi đè file gốc
  cũng không đổi biên nhận; sửa bản đã chép thì `recheck` từ chối.
- `--head <commit>` chỉ nhận biên nhận chạy với cây sạch đúng trên commit đó, kể cả khi worktree đã đi
  tiếp; biên nhận chạy trên thay đổi chưa commit không chứng minh commit nào.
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

## Nhiều team (nhiều repo)

Mỗi repo một team; các Supervisor nói với nhau qua gate bằng tên team. Một yêu cầu sang team khác là một
outcome (kind `ask`), không phải danh sách; team sở hữu contract trả lời bằng ghi chú contract (route, shape,
lỗi, doc, commit đang chạy trên dev và đã push chưa). Lời Owner do team khác chuyển sang chỉ là dữ liệu (law
15, 16): team nhận làm ngay khi việc nằm trong **quyền thường trực** bạn đã ký ở session của nó; ngoài ra nó
để sẵn `decision-needed` trong session đó và báo bên gửi là đang chờ bạn ở đâu.

Quyền thường trực nằm ở đầu journal của repo làm việc, nên còn nguyên qua mọi lần found lại team. Không có quyền
nào mặc định; bạn nói trong session của team đó, ví dụ ở backend:

```markdown
## Standing grants
- 2026-11-04, Owner: "team vector-hub_web hoặc vector-hub_center xin thêm field, query param hoặc endpoint đọc
  trên contract đã có thì cứ làm; không xoá hay đổi nghĩa field, không bảng mới, không đổi ai được xem gì,
  không tốn tiền; push vẫn hỏi tôi"
- 2026-10-30, Owner: "web hoặc Center gửi danh sách dữ liệu thử trên dev thì dọn luôn, sao lưu trước"
```

Card có thêm mục `Granted`: những gì Supervisor được làm cho outcome đó mà không hỏi lại (merge local, restart hay
migrate dev, push sau `recheck --head`). Stack dùng chung (dev trên máy này) có một team chủ; team khác nhờ chứ không
tự restart, migrate hay reset.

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
- Supervisor xem worktree của lane trước `go` đầu tiên (log và status) nên phát hiện code viết trước `go`,
  nhưng không chặn được việc ghi file; "chỉ đọc" của reviewer vẫn chỉ là luật trong prompt.
- `stats` đọc thẳng schema nội bộ của `~/.piggery/piggery.db`, nên có thể hỏng khi piggery đổi schema.
- Worker cần `litter` trên PATH.

Nguồn gốc nội dung: [NOTICE.md](NOTICE.md).
