# Chuyển một máy từ workroom sang litter

Mỗi máy đã cài workroom có ba thứ kéo agent về dây chuyền "spec → ticket → frontier → làm cho hết":

- các skill mattpocock được link trong `~/.agents/skills`;
- template `workroom`, `wr-review`, `studio`;
- rule `workroom-skills.md`, gắn vào mọi session `solo`.

`tools/retire-workroom.sh` gỡ cả ba rồi cài litter. Chạy lại bao nhiêu lần cũng được.

## Chạy

```bash
piggery ps                                   # không được còn team nào mở; nếu có: piggery --admin team down <id>
git clone git@github.com:MinhDuyDEV/litter.git ~/workspace/my-paseo/litter   # repo private
cd ~/workspace/my-paseo/litter && git pull --ff-only
sh tools/retire-workroom.sh                  # gỡ → ./install.sh → piggery restart (nếu daemon đang chạy)
```

Script dừng ngay nếu còn team đang mở, vì restart sẽ dừng các worker của team đó. Mọi thứ bị gỡ được cất
ở `~/.litter/backups/<thời điểm>-retire-workroom/`.

**Đừng chạy lại `install.sh` của workroom**: nó link lại toàn bộ skill mattpocock.

## Skill: bỏ và giữ

Script là nguồn sự thật: danh sách nằm ở các biến `DROP_*` ở đầu `tools/retire-workroom.sh`. Script chỉ
gỡ symlink; bản clone mattpocock (thường ở `~/.local/share/workroom/mattpocock-skills`) giữ nguyên.

| Bỏ, vì | Skill |
|---|---|
| Dây chuyền spec → ticket → frontier (`DROP_PIPELINE`) | `to-spec`, `to-tickets`, `implement-spec`, `implement`, `wayfinder`, `triage`, `setup-matt-pocock-skills`, `ask-matt` |
| Chỉ thêm việc, thêm docs (`DROP_ADDS_WORK`) | `retro`, `code-review`, `domain-modeling`, `grill-with-docs`, `improve-codebase-architecture` |
| Điều phối agent ngoài piggery (`DROP_OUTSIDE_PIGGERY`) | `chief-of-staff`, `claude-handoff` |
| Còn thử nghiệm, hoặc không dùng cho code (`DROP_UNUSED`) | `loop-me`, `setup-ts-deep-modules`, `writing-beats`, `writing-fragments`, `writing-shape` |

**Giữ**: `grilling` (dùng để chốt outcome card), `grill-me`, `diagnosing-bugs`, `tdd`, `prototype`,
`research`, `codebase-design`, `writing-for-agents`, `pr`, `wizard`, `handoff`, `teach`,
`to-questionnaire`, `wait-what`, và `impeccable` (không phải của mattpocock).

Không sửa nội dung skill nào. Bản clone mattpocock lúc chuyển đổi: `49dd158` (2026-10-09), khớp upstream.
Cập nhật clone: `git -C ~/.local/share/workroom/mattpocock-skills pull --ff-only`. Một skill mới từ
upstream **không** tự được link: muốn dùng thì tự link nó vào `~/.agents/skills`.

**Còn sót, vô hại**: `tdd/SKILL.md:38` vẫn viết "see the `code-review` skill". Trong litter, việc
refactor không có bước review riêng: Peer refactor trong scope của mình, reviewer chỉ đọc. File thuộc
upstream nên để nguyên.

## Sửa danh sách

- Bỏ thêm một skill: thêm tên vào biến `DROP_*` hợp lý, chạy lại script, cập nhật bảng ở trên.
- Lấy lại một skill: xoá tên khỏi `DROP_*`, rồi link lại từ backup:

  ```bash
  B=~/.litter/backups/<thời điểm>-retire-workroom
  awk -F'\t' '$1 == "<tên>"' "$B/skills-links.tsv" | while IFS="$(printf '\t')" read -r n t; do ln -sfn "$t" ~/.agents/skills/$n; done
  ```

- Lấy lại tất cả: bỏ `awk`, đọc thẳng cả file `skills-links.tsv`.

## Piggery

| Thứ | Script làm gì |
|---|---|
| `templates/workroom`, `templates/wr-review` | chuyển vào backup (`wr-review` cần `code-review`) |
| `templates/studio/manifest.yaml` | chuyển vào backup: card của studio trỏ vào thủ tục của workroom. `procedures/` và `tools/` của studio ở lại, vì taskforce `imp-*` và rule `impeccable-skills.md` dùng chúng |
| `rules/workroom-skills.md` | chuyển vào backup, bỏ entry của nó khỏi `prompts:` |
| `prompts:` trong `config.yaml` | bỏ `workroom/*` và `studio/*` khỏi các entry còn lại; `./install.sh` thêm `litter-law.md` và `general-policy.md` cho `litter/*` |

Sau khi chạy, `piggery template list` còn: các template built-in, `litter`, `wr-scout`, `imp-*`, và
`godkit-dual-lens` nếu máy có. Muốn trả lại một template: chép từ backup về `~/.piggery/templates/`,
chép `config.yaml` của backup về, rồi `piggery restart`.

## Model cần có trên máy

litter ghim model cứng trong `templates/litter/manifest.yaml`. Máy phải chạy được:

- Lead: pi `cliproxyapi/claude-sonnet-5-5`;
- reviewer: pi `cliproxyapi/gpt-6.1-sol`;
- peer: dsh `cliproxyapi/deepseek-v4.1-flash:1017-cloud`, thinking `max`. Model này phải có trong
  `~/.dsh/profiles/sdk/cordis.patch.yml`, và `~/.piggery/harness/dsh.json` phải có
  `DSH_PERMISSION_MODE=danger-full-access` để commit được trong worktree.

Kiểm nhanh:
`PIGGERY_DISABLED=1 pi -p --no-session --model cliproxyapi/claude-sonnet-5-5 "Reply with the single word: ok"`.

## Repo dự án (vector-hub)

- `git switch develop && git pull`: lấy `AGENTS.md` mới và bỏ `docs/agents/` (room law, triage labels,
  issue tracker, domain docs của mattpocock).
- Nếu ở gốc repo có `.pi/` (subagent của pi-myself) hoặc `.scratch/` (artifact của workroom) thì chuyển
  chúng ra ngoài repo, ví dụ vào `~/.litter/archive/`.

## Không đụng

- Repo `workroom`: extension `~/.pi/agent/extensions/impeccable-hook` trỏ vào nó, trên nhánh `studio`
  (`git fetch && git switch studio` nếu máy dùng hook này).
- Bản clone mattpocock và impeccable trong `~/.local/share/workroom/`.
