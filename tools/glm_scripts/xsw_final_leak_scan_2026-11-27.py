# -*- coding: utf-8 -*-
"""Собирает явный список носителей текста этого хода и прогоняет по нему единственную мерку leakcheck.py.

Нужно потому, что в площади скана живут файлы, которые сами являются выводом мерки: направить её же
отчёт в носитель из её glob нельзя - усечённый вход даёт rc=2 «Мерка ничего не проверила». Поэтому вывод
идёт во временный файл вне дерева сеанса, а снимк в measures/ кладётся отдельным копированием.

Запуск: python xsw_final_leak_scan_2026-11-27.py [--selftest] [--out D102-файл]
Только чтение носителей; пишет один указанный --out файл.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

GLM = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
SES = os.path.join(GLM, "2026-11-26_session")
SES29 = os.path.join(GLM, "2026-11-29_session")
SES1215 = os.path.join(GLM, "2026-12-15_session", "xsw-maintainer-reply")
LEAK = r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
MEM = os.path.expanduser(r"~\.qoder\memory")
PMEM = os.path.expanduser(r"~\.qoder\projects\E--eXample-Documents-Source-Github-Fork-xswitcher\memory")

NAMED = [os.path.join(SES, "pr-bodies", "pr%d.md" % i) for i in range(1, 6)] + [
    # Уходящие в сеть тексты этого хода: половины и собранные носители комментария и темы.
    os.path.join(SES, "outbox", n) for n in (
        "pr16-comment.md", "pr16-comment-ru.md", "pr16-comment-en.md",
        "regex-default-issue.md", "regex-default-issue-ru.md", "regex-default-issue-en.md")
] + [
    os.path.join(SES, "hashes.txt"),
    os.path.join(SES, "push-and-gates-plan.md"),
    os.path.join(SES, "maintainer-reply-34b0f04.md"),
    os.path.join(SES, "upstream", "asks-vs-impl.md"),
    # Текст ответа в чате этого хода: пишется в файл и сканируется ДО отправки (скан по артефактам письмо
    # не покрывает - набранный заново текст уносит находку в zero-й аргумент).
    os.path.join(SES, "chat-summary-2026-11-27.md"),
    # Ход 29.11: журнал проверки состояния и текст ответа в чате - оба пишутся по-русски.
    os.path.join(SES29, "state-check-2026-11-29.md"),
    os.path.join(SES29, "chat-summary-2026-11-29.md"),
    # Ход 15.12: разбор ответа мейнтейнера - цитаты, таблицы замеров, выводы по форме PR.
    os.path.join(SES1215, "answer-2026-12-14.md"),
    os.path.join(SES1215, "chat-answer-2026-12-15.md"),
    # Ход 15.12 (шаг 3 плана): тексты автору, тело PR и три тела коммитов - всё русско-английская проза.
    os.path.join(SES1215, "question-to-author.md"),
    os.path.join(SES1215, "pr-body-wipe.md"),
    os.path.join(SES1215, "msg-wipe-body.txt"),
    os.path.join(SES1215, "msg-e7a91a1.txt"),
    os.path.join(SES1215, "msg-verify-body.txt"),
    os.path.join(SES1215, "msg-45734bd.txt"),
    os.path.join(SES1215, "msg-verify-fix-body.txt"),
    os.path.join(SES1215, "msg-88d3aed.txt"),
    os.path.join(SES1215, "msg-verify-harden-body.txt"),
    os.path.join(SES1215, "msg-dd9607b.txt"),
    # Живой статус-борд плана: правится тем же ходом, что снимает мерку, и тоже русский текст.
    r"C:/Users/eXample/.qoder/plans/solemn-ledge-sparrow.md",
    # Страховка канона перед переносом run id: русский текст и там, и в исходнике.
    os.path.join(SES, "measures", "hashes-before-run-lines-1127.txt"),
    # Чекер правился этим ходом: новые русские комментарии и формулировки находок - тоже носитель.
    os.path.join(GLM, "2026-11-22_session", "scripts", "publish_pr_series.ps1"),
    # Снимок D133 ссылается на этот пуш-скрипт в плане, его русские комментарии - носитель.
    os.path.join(GLM, "2026-11-22_session", "scripts", "xsw_pr_push_series.py"),
    # Опрашиватель прогонов правился этим ходом (--out, отказ при пустом файле ожиданий).
    os.path.join(GLM, "2026-11-22_session", "scripts", "xsw_pr_poll_runs.py"),
]

SCRIPTS = [os.path.join(GLM, "scripts", n) for n in (
    "xsw_pr_bodies_slim_2026-11-26.py", "xsw_cascade5_rebuild_2026-11-27.py",
    "xsw_unit_restart_fix_2026-11-27.py", "xsw_body_numbers_2026-11-27.py",
    "xsw_gofmt_fold_2026-11-27.py", "xsw_final_verification_2026-11-27.py",
    "xsw_f1_and_links_2026-11-27.py", "xsw_new_feedback_2026-11-27.py",
    "xsw_post_push_accept_2026-11-27.py", "xsw_pr_reword_2026-11-27.py",
    "xsw_final_leak_scan_2026-11-27.py",
    # Проверка ci.yml: сами носители текста хода - в скриптах есть русские комментарии и вердикты.
    "xsw_ci_runs_audit_2026-11-27.py", "xsw_ci_local_replay_2026-11-27.py",
    "xsw_security_fold_2026-11-27.py", "ci-run-blocks-harness.py",
    "xsw_publish_check_1127.py",
    "xsw_reply_anchor_recheck_2026-11-27.py",
    "xsw_fold_residue_scan_2026-11-27.py",
    # Окно переноса gofmt-выравнивания: генератор носителя тоже правился (живой список тегов, строка-контракт).
    "xsw_gofmt_canon_2026-11-27.py", "xsw_hashes_after_rebase_2026-11-26.py",
    "xsw_gate_shapes_2026-11-27.py",
    # Предпушная обратимость десяти refs (носитель: сама мера печатает русские вердикты).
    "xsw_reversibility_before_push_2026-11-27.py",
    # Остаток syslog-слоя в каталогах, канале диагностики и SECURITY.md.
    "xsw_l10n_security_residue_2026-11-27.py",
    # PATCH тел PR #16-#20: новый инструмент шага 5.
    "xsw_pr_body_patch_2026-11-27.py",
    # Цепочка пост-пула и перенос run id в канон: оба пишут русские вердикты и саботируют вход.
    "xsw_after_push_chain_2026-11-27.py", "xsw_record_gate_runs_2026-11-27.py",
    # Битые ссылки в живых телах PR: имя с суффиксом, путь переписывал параллельный сеанс.
    "xsw_live_body_stale_refs_2026-11-27.py",
    # Отправка ответа и проверка записи: русские вердикты, тексты отказов и заголовок issue - носители.
    "xsw_send_reply_2026-11-27.py", "xsw_reply_sent_check_2026-11-27.py",
    # Паритет чисел между RU- и EN-половинами: вердикты и находки пишутся по-русски.
    "xsw_bilingual_token_parity_2026-11-27.py",
    # Почему мерж заблокирован: permissions/draft/причины формулируются по-русски.
    "xsw_merge_button_probe_2026-11-27.py",
    # Ход 29.11: живое состояние серии/форка и покрытие починки issue - все печатают русские вердикты.
    "xsw_live_state_2026-11-29.py", "xsw_fork_actions_prs_2026-11-29.py",
    "xsw_issue_fixes_in_series_2026-11-29.py", "xsw_release_artifact_contents_2026-11-29.py",
)]

# Снимки хода: только декодированный .txt. Два .raw - сырой cp866-вывод команды, D93-*.json - машинная
# мера, а D102 - файл вывода этой же мерки; все трое в площадь не входят намеренно.
MEASURE_STEMS = ["D85-publish-check-d84", "D86-leakcheck-final", "D87-container-gate-pr1",
                 "D88-container-gate-pr5", "D89-gofmt-fold-run", "D90-gofmt-and-gate-after-fold",
                 "D92-second-fold-declined", "D94-body-numbers-after-fold",
                 "D95-publish-check-after-fold", "D96-verify-rebuild-after-fold",
                 "D97-publish-check-d96", "D98-leakcheck-final", "D99-final-verification",
                 "D100-leakcheck-after-d99", "D101-plan-only", "D102-leakcheck-carriers",
                 "D103-push-plan-check", "D105-f1-fixes-and-compare-links",
                 "D106-maintainer-feedback-scan", "D107-prepush-refs", "D108-postpush-accept-gate",
                 "D120-ci-actions-audit", "D121-ci-local-replay-quick", "D122-govulncheck-pr4",
                 "D123-ci-local-replay-full", "D124-publish-check-after-security-fold",
                 "D125-bodies-check-on-D110", "D126-ci-runblocks-harness",
                 "D127-govulncheck-pr4", "D128-tip-msg-artifacts",
                 "D130-publish-check-and-selftests", "D132-harness-tip-pr5",
                 "D133-push-list-after-fold", "D135-reply-anchors-recheck", "D137-fold-residue-scan",
                 "D135a-reply-anchors-carrier-bugs", "D139-bodies-numbers-vs-git-postfold",
                 "D140-pr-state-before-pool", "D140b-pr-state-before-pool-full",
                 "D142-final-verification-postfold", "D144-gate-shapes-vs-ci-yml",
                 # Окно переноса gofmt-выравнивания в introduce-коммит: новый канон и починки мер.
                 "D153-bodies-check-and-numbers-on-new-canon",
                 "D154-final-verification-new-canon", "D155-fold-anchors-publish-pushlist",
                 "D156-fold-anchors-after-canon-fix", "D157-reply-anchors-reads-doc",
                 "D157b-reply-anchors-countercheck", "D158-publish-check-new-canon",
                 "D159-gofmt-by-canon-container", "D159b-gofmt-by-canon-contract",
                 "D160-measures-after-carrier-fix", "D161-gofmt-contract-by-canon",
                 "D162-ci-replay-full-new-canon", "D163-gate-shapes-by-canon",
                 "D164-reply-anchors-after-length-fix", "D165-syslog-ownership-in-reply",
                 "D165b-reply-ownership-countercheck", "D166-ci-replay-quick-fixed-cache",
                 "D166b-ci-replay-quick-after-stamp-fix", "D168-tip-msg-artifacts-new-canon",
                 "D171-new-feedback-check", "D172-live-state-before-pool",
                 "D173-accept-selftest-new-canon", "D174-push-plan-check-live",
                 "D176-reversibility-before-push", "D176b-reversibility-after-verify-tags",
                 "D176c-reversibility-countercheck", "D177-reply-anchors-after-tag-line",
                 "D180-l10n-security-residue", "D180b-l10n-security-countercheck",
                 "D181-publish-check-after-tag-line", "D182-expected-file-vs-canon",
                 "D182b-poller-preflight-before-push", "D183-body-patch-dryrun",
                 "D183b-body-gate-selftest", "D185-chain-selftest", "D186-push-plan-at-push-time",
                 "D187-push-executed", "D188-remote-after-push", "D189-gate-runs-after-push",
                 "D190-publish-check-after-push", "D191-accept-after-push",
                 "D192-record-gate-runs-check", "D193-record-gate-runs-write",
                 "D194-publish-check-with-runs", "D195-accept-second",
                 "D197-body-patch-dry-after-push", "D198-leakcheck-post-push",
                 "D199-pr-state-after-push", "D200-pr-state-vs-current-canon",
                 "D201-stale-refs-selftest", "D202-live-body-stale-refs",
                 # Окно пост-пуловой правки тел: PATCH, снятие находок и перегенерация со ссылкой на run.
                 "D203-leakcheck-final", "D203-stdout", "D204-body-patch-send",
                 "D205-stale-refs-after-patch", "D206-chain-full-after-patch",
                 "D207-bodies-regen-with-runlink", "D208-bodies-check", "D209-body-patch-dry-2",
                 # Вторая волна PATCH и пост-приёмка: dry/send, переснятый rc-исправленный снимок,
                 # publish-check, приёмка, цепочка, контрпроверка ps1, Verification и сверка чисел.
                 "D210-body-patch-send-2", "D211-stale-refs-after-patch-2",
                 "D212-stale-refs-selftest-fixed", "D213-publish-check-after-body-fix",
                 "D214-accept-after-body-fix", "D215-chain-full-after-body-fix",
                 "D216-pr-state-countercheck-1", "D217-verification-local-final",
                 "D218-body-numbers-after-body-fix", "D219-leakcheck-final-2",
                 "D220-reply-order-gates-selftest", "D221-reply-patch-bilingual",
                 "D222-sent-check-selftest", "D223-sent-check-bilingual",
                 "D224-bilingual-token-parity", "D225-leakcheck-final-3",
                 "D226-leakcheck-final-4", "D227-merge-blocked-reasons",
                 # Ход 29.11: живое состояние серии, Actions форка, покрытие починки и содержимое артефакта.
                 "D229-live-state-1129", "D230-issue-fixes-in-series",
                 "D231-fork-actions-prs", "D233-dist-artifact",
                 # Снимки этого же хода, снятые до правки памяти: пересъёмка обязана проверять и их.
                 "D234-leakcheck-final-6", "D234-stdout",
                 # Ход 15.12: пересъёмка живого состояния (его ответ в #16) и снимки сканов между правками памяти.
                 "D235-leakcheck-final-7", "D235-stdout", "D240-live-state-1215",
                 "D243-wipe-carrier-1215", "D244-verify-static-gates",
                 "D245-carrier-no-go-gates",
                 "D246-carrier-compilability-no-go",
                 "D247-live-state-recheck-1215",
                 "D248-carrier-types-and-locals",
                 "D249-plan-completion-audit",
                 "D250-gate-dependency-coverage",
                 "D251-gate-shell-hardening"]
MEASURES = [os.path.join(SES, "measures", s + ".txt") for s in MEASURE_STEMS]


def tip_bodies():
    """Файлы тел коммитов пяти tips (msg-<sha>.txt) - имена берутся из канона, не из памяти.

    Рядом в каталоге лежат msg-<hash>.txt другого диалога (dev-ветки Strata): подставить их сюда означало
    бы выставлять чужой текст как мои носители, поэтому список собирается по строкам вида
    `pr/1-daemon-rig  tip 7323dd1  (<full sha>)` из hashes.txt, а не glob'ом по каталогу.
    """
    text = open(os.path.join(SES, "hashes.txt"), encoding="utf-8").read()
    sha = re.findall(r"^pr/(\d)-\S+\s+tip ([0-9a-f]{7})\b", text, re.M)
    return [os.path.join(SES, "msg-%s.txt" % s) for _, s in sha]


BODIES = tip_bodies()

MEMORY = [os.path.join(MEM, "MEMORY.md"), os.path.join(MEM, "feedback-verify-dont-assume.md"),
          os.path.join(PMEM, "MEMORY.md"), os.path.join(PMEM, "project-xswitcher-state.md")]


def carriers():
    return NAMED + SCRIPTS + MEASURES + BODIES + MEMORY


def audit():
    missing = [p for p in carriers() if not os.path.isfile(p)]
    print("площадь: именованных %d, скриптов %d, снимков мер %d, тел коммитов %d, файлов памяти %d - всего %d"
          % (len(NAMED), len(SCRIPTS), len(MEASURES), len(BODIES), len(MEMORY), len(carriers())))
    print("отсутствует: %d" % len(missing))
    for p in missing:
        print("  НЕТ %s" % p)
    empty = [p for p in carriers() if os.path.isfile(p) and os.path.getsize(p) == 0]
    print("пустых: %d" % len(empty))
    for p in empty:
        print("  ПУСТО %s" % p)
    return 0 if not missing and not empty else 1


def run(out_path):
    rc = audit()
    if rc:
        print("скан не запущен: площадь неполная")
        return rc
    proc = subprocess.run([sys.executable, LEAK, "--prose"] + carriers(),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    report = (proc.stdout or "") + (proc.stderr or "")
    print("--- вывод мерки (rc=%d) ---" % proc.returncode)
    print(report.rstrip())
    if out_path:
        tmp = out_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write("===== площадь: %d носителей = именованных %d + скриптов %d + снимков мер %d "
                     "+ тел %d + памяти %d =====\n" % (len(carriers()), len(NAMED), len(SCRIPTS),
                                                        len(MEASURES), len(BODIES), len(MEMORY)))
            for p in carriers():
                fh.write("  %s\n" % p.replace("\\", "/").replace(GLM.replace("\\", "/"), "glm"))
            fh.write("===== прогон leakcheck.py --prose =====\n")
            fh.write(report)
            fh.write("rc=%d\n" % proc.returncode)
        print("черновик снимка: %s" % tmp)
    return proc.returncode


def selftest():
    """Контрпроверка: тот же скан на испорченном входе обязан быть красным, иначе мерка холостая.

    Символ собирается кодовой точкой, а не литералом: файл скрипта сам входит в площадь скана, и живая
    цитата утечки вернулась бы находкой в собственный носитель.
    """
    bad = os.path.join(os.environ.get("TEMP", "/tmp"), "leak_selftest_bad.txt")
    probe = "сводка " + chr(0x6d4b) + " готово"
    with open(bad, "w", encoding="utf-8") as fh:
        fh.write(probe + "\n")
    proc = subprocess.run([sys.executable, LEAK, "--prose", bad],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("контрпроверка: испорченный вход -> rc=%d, непустой отчёт=%s (ожидалось rc ненулевой)"
          % (proc.returncode, bool(proc.stdout.strip())))
    print(proc.stdout.rstrip()[:400])
    os.remove(bad)
    print("итог: %s" % ("мерка живая" if proc.returncode else "МЕРКА ХОЛОСТАЯ"))
    return 0 if proc.returncode else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    # Канал stdout на Windows - cp1251, а в отчёте мерки есть «≠»: печать без явной кодировки падает
    # UnicodeEncodeError и подменяет красный прогон синим исключением.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.selftest:
        return selftest()
    return run(a.out)


if __name__ == "__main__":
    sys.exit(main())
