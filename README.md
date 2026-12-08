# litter

Template piggery cho **một outcome mỗi lần**: card có tiêu chí D1…Dn, chỉ dừng hỏi bạn ở **phanh**, xong
là có **biên nhận** cho từng D#. Mỗi máy có thêm một **Director** cho việc trải nhiều repo. Xem trong
Paseo bằng PigMonitor.

## Ý tưởng

1. **Outcome là lời của bạn**: một hành trình người dùng hoặc một câu hỏi. Spec, ticket, ADR, docs chỉ là
   context và phương án đang thử.
2. **Chỉ phanh mới chờ bạn** (law 3): P1 dữ liệu thật, migration, schema · P2 auth, secret · P3 contract công
   khai · P4 tiền, quota trả phí · P5 push, merge lên nhánh chung, deploy, publish · P6 nhắn ra ngoài team ·
   P7 đổi nghĩa của "xanh" (CI, gate, config lint/test, test bị yếu đi, AGENTS.md, `.litter.json`, prompt
   của litter) · P8 cài hoặc sửa config toàn máy. Trong card và `Granted` thì Lead gửi `plan` rồi làm luôn;
   plan đụng phanh chưa cấp, hoặc đổi Outcome hay một D#, mới chờ `go`.
3. **Xong là có biên nhận**: `litter verify` ghi kết quả check gắn với đúng commit; `litter check-handback`
   đối chiếu handback với git và biên nhận; bạn hoặc Director nghiệm thu bằng `litter accept`.

## Luồng

```text
Bạn ⇄ Director (một mỗi máy, ~/workspace/litter-hq)       — khi việc trải nhiều repo, hoặc chưa biết thuộc repo nào
        │  program P<nn>: lời bạn · D1…Dn · contract chung · thứ tự · các part
        ├─ scout (đọc code ở commit cố định, trả lời có path:line)
        └─ task ──▶ Supervisor của từng repo                (Director không bao giờ nhắn Lead hay Peer)
Bạn ⇄ Supervisor (session pi của bạn trong repo, gate)    — khi việc chỉ nằm trong một repo
        │  card: Outcome · Why now · Not now · Done check D1…Dn · Budget · Unknowns · Granted
        ├─ scout
        └─ Lead ── plan ──▶ Supervisor  (chờ go chỉ khi đụng phanh hoặc đổi Outcome/D#)
             ├─ peer ×≤2   nói thẳng với Lead, không qua Supervisor
             ├─ reviewer   model khác họ với người viết, chỉ đọc, chỉ khi plan nêu rủi ro
             └─ scout
```

| Vai | Harness / model (máy này) | Khi nào |
|---|---|---|
| director | session của bạn trong `litter-hq` | việc nhiều repo |
| supervisor | session của bạn trong repo | luôn có |
| lead | pi · `cliproxyapi/claude-sonnet-5-5`, thinking `high` | một mỗi lane, tối đa 6 |
| peer | pi · `cliproxyapi/claude-sonnet-5-5`, thinking `medium` | tối đa 2 mỗi lane |
| reviewer | pi · `cliproxyapi/mistral-glm-5.4` (GLM 5.4 qua Mistral), thinking `high` | chỉ khi có rủi ro |
| scout | pi · `cliproxyapi/claude-haiku-5-5`, thinking `medium` | khi câu hỏi trả lời được bằng đọc code |

Model nằm trong `roles:` của `~/.piggery/config.yaml` (`"litter/<vai>"`, `"litter-director/scout"`);
`./install.sh` chỉ ghi entry còn thiếu. Piggery đọc `config.yaml` mỗi lần spawn, không cần restart; worker
đang chạy đọc lại bằng `piggery reload <worker>`, đổi model tức thì bằng `piggery model <worker>`.
(`mistral/zai-glm-5-4` gọi thẳng bằng key Vibe bị 403, nên đi qua cliproxyapi. GLM 5.4 chỉ có thinking `low`,
`high`, `max`: đặt `medium` thì pi chạy `high` và piggery từ chối mở worker.)

Repo cần ít lane hơn, hoặc có tài nguyên phải chạy lần lượt, ghi vào `AGENTS.md` của repo: luật của project
thắng khi nó chặt hơn law.

## Cài

Cần piggery v0.11 trở lên.

```bash
./install.sh   # selftest + budget → template litter, litter-director, law → ~/.litter/forms → ~/.local/bin/litter
               # → skill vào ~/.agents/skills → pi-utils ra khỏi worker → prompts: + roles: → piggery check → litter doctor
litter doctor  # máy đã đủ cho litter chưa (chỉ đọc)
```

Installer chạy lại bao nhiêu lần cũng được; file bị thay giữ ở `~/.litter/backups/<thời điểm>/`; nếu
`piggery check` từ chối thì `config.yaml` được trả về như cũ. Máy cũ còn workroom: `sh tools/retire-workroom.sh`
([docs/MIGRATE.md](docs/MIGRATE.md)). Journal kiểu cũ `~/.litter/journal/<repo>.md`: `python3
tools/split-journal.py` (chạy thử) rồi `--apply` để tách sang `~/.litter/repos/<repo>/`.

## Dùng

**Một repo**: mở session pi trong repo và nói *"found a litter team: <điều bạn muốn có>"*. Supervisor chốt card
với bạn rồi mới mở lane. File của nó ở `~/.litter/repos/<repo>/`, dùng chung cho mọi team mở ở repo đó:
`grants.md`, `notes.md` (≤150 dòng), `known.md`, `roadmap.md`, `decisions.md`, `cards/`, `handbacks/`,
`scouts/`, `journal/<YYYY-MM>.md`.

**Nhiều repo**: `litter director init` (mặc định `~/workspace/litter-hq`, một repo git chỉ trên máy), mở
session pi ở đó và nói *"found a litter-director team"*. Ghi các repo vào `repos.md`. Director chia việc thành
program, gửi từng part cho Supervisor của repo, nghiệm thu bằng biên nhận và cho land theo thứ tự (bên cung
cấp contract trước). Phanh không bao giờ cấp qua Director: bạn cấp ở session của repo đó. `litter director
check` từ chối Director thứ hai hoặc Director chạy sai thư mục.

Các form nằm ở `~/.litter/forms/`: `program`, `handback`, `report`, `decision-needed`, `scout-question`.

```bash
litter verify -- pnpm test                          # in "<VERDICT> <receipt>"; exit 0 chỉ khi PASS
litter verify --kind runtime --name signup --pre "<doctor>" --artifact out/end.png --unverified 'Safari' -- node e2e/journeys/signup.mjs
litter verify --cwd ../web --with ../api --kind runtime -- …   # hành trình qua hai repo: biên nhận ghi cả hai HEAD
litter verify --fails-at <base> -- pnpm test        # PASS chỉ khi test (chép sang base) FAIL ở base: test thật sự bắt được thay đổi
litter verify --again 'đếm flake' -- pnpm test      # chạy lại dù đã có PASS y hệt (mặc định dùng lại receipt đó)
litter recheck <receipt> --head <commit>            # REFUSED nếu không PASS hoặc code, input, log, artifact đã đổi
litter repro <fail-receipt> <pass-receipt>          # bug fix: cùng check, FAIL trước, PASS sau
litter delta <base>..<head> --protected             # file, dòng, test bị yếu đi, lệnh tắt lint/type, khái niệm, file phanh
litter check-handback <file> --card <card>          # handback khớp git, mỗi D# có biên nhận của đúng lệnh hay gate card ghi, mỗi suppression có lý do
litter accept --handback <file> --decision ACCEPT --caught-by <…> [--preventable-by lint|type|test|structure]
litter push                                         # chỉ push khi không bị tụt sau, không lộ secret, biên nhận còn đứng
litter wt-check <worktree>                          # xoá worktree có mất gì không
litter stats <team> | litter stats --accepts <repo|all>   # --accepts: cả revert và commit `fix` chạm lại trong 14 ngày sau nghiệm thu
python3 tools/eval.py run                           # 7 kịch bản chấm bằng git và piggery.db; chạy trước và sau khi sửa prompt
```

- Verdict: `PASS`, `FAIL`, `BLOCKED` (môi trường: `--pre` hỏng, quá giờ, thiếu artifact), `STALE` (code đổi
  trong lúc chạy).
- `--kind`: `test`, `runtime` (lái hành trình trên bản build đang chạy), `analysis`. Suite xanh không phải
  hành trình chạy.
- Biên nhận gắn HEAD, thay đổi trên file tracked, file untracked không bị ignore, file `--input`, và script
  check nằm ngoài repo. Service bên ngoài thì không: khai bằng `--input` hoặc `--pre`.
- Cùng check, cùng code, đã có PASS còn đứng: `verify` in lại receipt đó thay vì chạy (`--again <lý do>` để
  chạy lại). Check `runtime` hoặc có `--pre` thì luôn chạy, vì thế giới của nó nằm ngoài digest.
- `--fails-at <base>` chạy check ở base trong worktree nháp, chép test mới/đổi vào, mượn `node_modules`/`.venv`
  qua symlink; check vẫn PASS ở base thì verdict là FAIL (test không chứng minh thay đổi).

Khái niệm theo repo và file phanh (`delta --protected` báo khi chúng bị đổi, đọc ở base) khai trong `.litter.json`:

```json
{"concepts": [
  {"name": "prisma model/enum", "paths": ["prisma/**/*.prisma"], "line": "^\\s*(model|enum)\\s+\\w+"},
  {"name": "web page", "paths": ["apps/**/page.tsx"], "file": true}
],
 "protected": {"P1": ["drizzle/**"], "P7": ["test/model/**", "test/lock-order.known"]}}
```

## Skill

Cài vào `~/.agents/skills`, nên mọi session pi (kể cả worker của piggery) đều thấy:

| Skill | Ai dùng, khi nào |
|---|---|
| `litter-journeys` | D# `runtime` chưa có driver trong repo, hoặc driver hỏng hay chập chờn |
| `litter-investigate` | trước khi nêu nguyên nhân hay đề xuất fix một bug, flake, chậm |
| `litter-measure` | trước khi báo một con số làm bằng chứng |
| `litter-retro` | khi bạn xin retro, hoặc sửa cùng một lỗi lần thứ hai |

## Cấu trúc

```text
templates/litter/                  supervisor · lead · peer · reviewer · scout: manifest + prompts
templates/litter-director/         director · scout (scout.md là bản chép của templates/litter)
templates/AGENTS-snippet.md        đoạn dán vào AGENTS.md của repo sản phẩm: số lane, driver hành trình, chủ stack dev
rules/litter-law.md                16 luật, cho litter/* và litter-director/*
forms/                             program · handback · report · decision-needed · scout-question
skills/                            4 skill ở trên
hq/                                khung thư mục của Director (litter director init chép ra)
tools/litter.py                    mọi lệnh litter (chỉ stdlib Python)
tools/selftest.sh                  mỗi lời hứa của litter.py một check
tools/budget.sh                    trần số từ của từng prompt và skill (chỉ được hạ)
tools/split-journal.py             tách journal kiểu cũ
tools/eval.py                      eval cho prompt: repo nháp, session pi thật, chấm tất định
docs/promoted.md                   mỗi thay đổi rút ra từ retro
docs/measure.md                    số nền trước bản này và tiêu chí giữ hay bỏ Scout, Director, reviewer GLM
AGENTS.md                          luật khi sửa chính litter
install.sh
```

## Giới hạn

- **Bản này chưa chạy với một outcome thật.** Cổng nghiệm thu là một outcome đi trọn từ card tới
  `litter accept`, rồi so `litter stats --accepts` với các lần chạy trước.
- Phanh và "chỉ đọc" của reviewer và scout vẫn là luật trong prompt; litter chỉ phát hiện sau (`delta
  --protected`, `check-handback`), không chặn việc ghi file.
- `stats <team>` đọc thẳng schema nội bộ của `~/.piggery/piggery.db`, có thể hỏng khi piggery đổi schema.
- Worker cần `litter` trên PATH.

Nguồn gốc nội dung: [NOTICE.md](NOTICE.md).
