@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\cmake.exe" --build "F:\tmp\upstream-0.2.23-build" --target q36_prompt_route_test q36_metadata_test native_expert_parity prefill_fused_iq_test prefill_fused_q36_test dot_x4_test tail_skip_default_test strata_reader_layout_test ink_draft_rule_test ink_sm120_table_test ink_tail_skip_test ink_vision_policy_test expert_layout_test file_expert_source_test -j 4
