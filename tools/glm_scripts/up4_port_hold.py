#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Port the upstream serve-hold feature (nc_main.cpp delta of upstream/main 464a7bde8) into our
split cli parts (cli/main_parse.cuh, cli/main_entry.cuh, cli/main.cpp).  Run inside the merge worktree."""
import pathlib
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")


def sub1(t, old, new, label):
    assert t.count(old) == 1, (label, t.count(old), old[:70])
    return t.replace(old, new)


N = "\n"
p = root / "engine/src/nemochonk/cli/main_entry.cuh"
t = p.read_text(encoding="utf-8")
t = sub1(t, N.join([
    "            eng.reset_stats();",
    "            int gen_cnt = 0;",
    ""]),
    N.join([
        "            auto hold = strata::core::slot_hold_from(hold_n, hold_id, hold_n > 0 && hold_id >= 0);",
        "            eng.reset_stats();",
        "            int gen_cnt = 0;",
        ""]), "hold init")
t = sub1(t, N.join([
    '                std::printf("T %d\\n", next_id);',
    "                std::fflush(stdout);",
    "                gen_cnt++;",
    "                if (next_id == TekkenTokenizer::ID_EOS) {"]),
    N.join([
        '                std::printf("T %d\\n", next_id);',
        "                std::fflush(stdout);",
        "                gen_cnt++;",
        "                strata::core::slot_hold_emitted(hold, next_id);",
        "                if (next_id == TekkenTokenizer::ID_EOS) {"]), "emit1")
t = sub1(t, N.join([
    "                if (gen_cnt >= max_new || eng.cur_pos() >= opts.max_ctx) {",
    '                    finish = "length";',
    "                    break;",
    "                }",
    "                if (is_stopped()) {",
    '                    finish = "stopped";',
    "                    break;",
    "                }",
    "                if ((pl.mtp_loaded || opts.lookup_min_match > 0) && (temp <= 0.0f || opts.mtp_sample)) {",
    "                    std::vector<int> step_toks;",
    "                    const bool step_ok = temp <= 0.0f",
    "                        ? eng.step_mtp_greedy(next_id, opts.mtp_depth, step_toks, err)",
    "                        : eng.step_mtp_sample(next_id, opts.mtp_depth, sp, rng, step_toks, err);"]),
    N.join([
        "                if (gen_cnt >= max_new || eng.cur_pos() >= opts.max_ctx) {",
        '                    finish = "length";',
        "                    break;",
        "                }",
        "                if (strata::core::slot_hold_reached(hold, gen_cnt, max_new)) {",
        '                    finish = "hold";',
        "                    break;",
        "                }",
        "                if (is_stopped()) {",
        '                    finish = "stopped";',
        "                    break;",
        "                }",
        "                if ((pl.mtp_loaded || opts.lookup_min_match > 0) && (temp <= 0.0f || opts.mtp_sample)) {",
        "                    const int step_max_drafts = hold.on",
        "                        ? nc_serve_max_drafts(gen_cnt, strata::core::slot_cap(max_new, hold))",
        "                        : -1;",
        "                    std::vector<int> step_toks;",
        "                    const bool step_ok = temp <= 0.0f",
        "                        ? eng.step_mtp_greedy(next_id, opts.mtp_depth, step_toks, err, step_max_drafts)",
        "                        : eng.step_mtp_sample(next_id, opts.mtp_depth, sp, rng, step_toks, err, step_max_drafts);"]), "mtp step")
t = sub1(t, N.join([
    '                            std::printf("T %d\\n", tid);',
    "                            std::fflush(stdout);",
    "                            gen_cnt++;",
    "                            if (tid == TekkenTokenizer::ID_EOS) {",
    '                                finish = "stop";',
    "                                stop_loop = true;",
    "                                break;",
    "                            }",
    "                            if (gen_cnt >= max_new) {",
    '                                finish = "length";',
    "                                stop_loop = true;",
    "                                break;",
    "                            }"]),
    N.join([
        '                            std::printf("T %d\\n", tid);',
        "                            std::fflush(stdout);",
        "                            gen_cnt++;",
        "                            strata::core::slot_hold_emitted(hold, tid);",
        "                            if (tid == TekkenTokenizer::ID_EOS) {",
        '                                finish = "stop";',
        "                                stop_loop = true;",
        "                                break;",
        "                            }",
        "                            if (gen_cnt >= max_new) {",
        '                                finish = "length";',
        "                                stop_loop = true;",
        "                                break;",
        "                            }",
        "                            if (strata::core::slot_hold_reached(hold, gen_cnt, max_new)) {",
        '                                finish = "hold";',
        "                                stop_loop = true;",
        "                                break;",
        "                            }"]), "emit2")
t = sub1(t, N.join([
    "            if (gen_cnt > 0 && image_paths.empty() && eng.cur_pos() >= 16) {",
    "                eng.save_prefix_checkpoint();"]),
    N.join([
    "            if (gen_cnt > 0 && image_paths.empty() && eng.cur_pos() >= 16 &&",
    '                std::strcmp(finish, "hold") != 0 && std::strcmp(finish, "stopped") != 0) {',
    "                eng.save_prefix_checkpoint();"]), "checkpoint")
t = sub1(t, N.join(["    uint64_t seed = 42;", ""]),
         N.join(["    uint64_t seed = 42;", "    bool seed_explicit = false;", ""]), "seed_explicit")
t = sub1(t, '        else if (a == "--seed") { uint64_t uv = seed; if (parse_u64_safe(nx(), uv)) seed = uv; }',
         '        else if (a == "--seed") { uint64_t uv = seed; if (parse_u64_safe(nx(), uv)) { seed = uv; seed_explicit = true; } }', "cli --seed")
t = sub1(t, N.join(["        http_cfg.default_seed = seed;", ""]),
         N.join(["        http_cfg.default_seed = seed;", "        http_cfg.has_default_seed = seed_explicit;", ""]), "http_cfg seed")
p.write_text(t, encoding="utf-8", newline="\n")
print("main_entry.cuh patched")

p = root / "engine/src/nemochonk/cli/main_parse.cuh"
t = p.read_text(encoding="utf-8")
t = sub1(t, '    std::printf("READY %d stop\\n", eng.max_ctx());',
         '    std::printf("READY %d stop hold\\n", eng.max_ctx());', "READY")
t = sub1(t, N.join([
    "            uint64_t seed = 42;",
    "            bool prefill_only = false;"]),
    N.join([
    "            int hold_n = -1, hold_id = -1;",
    "            uint64_t seed = 0;",
    "            bool has_seed = false;",
    "            bool prefill_only = false;"]), "serve vars")
t = sub1(t, N.join([
    '                    } else if (k == "seed") {',
    "                        uint64_t uv = seed;",
    "                        if (parse_u64_safe(v, uv)) seed = uv;"]),
    N.join([
    '                    } else if (k == "seed") {',
    "                        uint64_t uv = 0;",
    "                        if (parse_u64_safe(v, uv)) { seed = uv; has_seed = true; }"]), "serve seed")
t = sub1(t, N.join([
    '                    } else if (k == "image") {',
    "                        image_paths.push_back(nc_decode_serve_path(v));",
    "                    }"]),
    N.join([
    '                    } else if (k == "image") {',
    "                        image_paths.push_back(nc_decode_serve_path(v));",
    '                    } else if (k == "hold") {',
    "                        nc_parse_serve_hold(v, hold_n, hold_id);",
    "                    }"]), "serve hold parse")
t = sub1(t, "            std::mt19937_64 rng(seed);",
         "            std::mt19937_64 rng(has_seed ? seed : nc_random_seed());", "serve rng")
p.write_text(t, encoding="utf-8", newline="\n")
print("main_parse.cuh patched")

p = root / "engine/src/nemochonk/cli/main.cpp"
t = p.read_text(encoding="utf-8")
t = sub1(t, '#include "main_entry.cuh"\n', '#include "main_entry.cuh"\n#include "strata/core/serve_stop_bound.hpp"\n', "include")
p.write_text(t, encoding="utf-8", newline="\n")
print("main.cpp patched")
