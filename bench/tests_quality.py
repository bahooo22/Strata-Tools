#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline selftest for the benchmark parsers/scorers (quality_eval, ifeval_eval, eval_humaneval).

Run: python -X utf8 tests_quality.py
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
import quality_eval as qe  # noqa: E402
import ifeval_eval as ie  # noqa: E402

fails = []


def ck(cond, name):
    if not cond:
        fails.append(name)
        print("FAIL", name)


def t_letter():
    A = set("ABCD")
    ck(qe.pick_letter("B", A) == "B", "letter bare")
    ck(qe.pick_letter("B. the distance between molecules", A) == "B", "letter prefixed option")
    ck(qe.pick_letter("Answer: C", A) == "C", "letter explicit")
    ck(qe.pick_letter("The answer is (D).", A) == "D", "letter parenthesized")
    ck(qe.pick_letter("**A**", A) == "A", "letter bold")
    ck(qe.pick_letter("Hmm, 30 is not among the choices.", A) == "", "letter never in prose word (Hmm)")
    ck(qe.pick_letter("The mass of a carbon atom is determined by the number of protons", A) == "", "no letter inside prose words")
    ck(qe.pick_letter("2", set("12")) == "2", "numeric label allowed set")
    ck(qe.pick_letter("E", set("ABCD")) == "", "letter outside allowed")
    ck(qe.pick_letter("Answer: A, not B", A) == "A", "answer prefix wins")
    ck(qe.pick_letter("Ответ: B", A) == "B", "letter ru explicit")


def t_number():
    ck(qe.parse_number("... #### 42") == "42", "number ####")
    ck(qe.parse_number("The answer is 1,234.") == "1234", "number comma")
    ck(qe.parse_number("so we get -3.5 at the end") == "-3.5", "number float neg")
    ck(qe.parse_number("no digits here") == "", "number none")


def t_math():
    ck(qe._norm_math("\\left( 3, \\frac{\\pi}{2} \\right)") == qe._norm_math("(3,\\frac{\\pi}{2})"), "math norm")
    g = "\\left( 3, \\frac{\\pi}{2} \\right)"
    ck(qe.parse_math("Thus the answer is \\boxed{\\left( 3, \\frac{\\pi}{2} \\right)}.", g) == qe._norm_math(g), "math boxed")
    ck(qe.parse_math("The answer is (3, \\frac{\\pi}{2})", g) == qe._norm_math(g), "math in text")
    ck(qe.parse_math("we conclude 7", "7") == "7", "math number boxed-less")
    ck(qe.parse_math("\\boxed{\\frac{1}{2}}", "\\frac{1}{2}") == "\\frac{1}{2}", "math frac boxed")


def t_ifeval():
    S = ie.score_instr
    ck(S("hello world", "punctuation:no_comma", {}) is True, "if no_comma ok")
    ck(S("hello, world", "punctuation:no_comma", {}) is False, "if no_comma fail")
    ck(S("one two three", "length_constraints:number_words", {"relation": "at least", "num_words": 3}), "if words>=")
    ck(not S("one two", "length_constraints:number_words", {"relation": "at least", "num_words": 3}), "if words<")
    ck(S("a b", "length_constraints:number_words", {"relation": "less than", "num_words": 3}), "if words<lt")
    ck(S("One. Two! Three?", "length_constraints:number_sentences", {"relation": "at least", "num_sentences": 3}), "if sents")
    ck(S("p1\n\np2", "length_constraints:number_paragraphs", {"num_paragraphs": 2}), "if paras")
    ck(not S("p1\np2", "length_constraints:number_paragraphs", {"num_paragraphs": 2}), "if paras fail")
    ck(S("p1\n\np2\n\np3\n\nweekend starts now", "length_constraints:nth_paragraph_first_word", {"first_word": "weekend", "num_paragraphs": 4, "nth_paragraph": 4}), "if nth first word")
    ck(S("I use python and docker", "keywords:existence", {"keywords": ["python", "docker"]}), "if kw exist")
    ck(not S("I use python", "keywords:existence", {"keywords": ["python", "docker"]}), "if kw exist fail")
    ck(S("I do not discuss it", "keywords:forbidden_words", {"forbidden_words": ["rock"]}), "if forbidden ok")
    ck(not S("The rock is here", "keywords:forbidden_words", {"forbidden_words": ["rock"]}), "if forbidden fail")
    ck(S("story and story", "keywords:frequency", {"relation": "at least", "keyword": "story", "frequency": 2}), "if kw freq")
    ck(S("###", "keywords:letter_frequency", {"let_relation": "at least", "letter": "#", "let_frequency": 3}), "if letter freq")
    ck(S("a *one* b *two* c", "detectable_format:number_highlighted_sections", {"num_highlights": 2}), "if highlights")
    ck(S("* a\n* b\n- c", "detectable_format:number_bullet_lists", {"num_bullets": 3}), "if bullets")
    ck(S("<<My Title>>\ntext", "detectable_format:title", {}), "if title")
    ck(S('{"a": 1}', "detectable_format:json_format", {}), "if json")
    ck(S('```json\n{"a": 1}\n```', "detectable_format:json_format", {}), "if json fence")
    ck(not S("not json", "detectable_format:json_format", {}), "if json fail")
    ck(S("PARAGRAPH one text PARAGRAPH two", "detectable_format:multiple_sections", {"section_spliter": "PARAGRAPH", "num_sections": 2}), "if sections")
    ck(S("My answer is yes.", "detectable_format:constrained_response", {}), "if constrained")
    ck(S("a [name] and [date]", "detectable_content:number_placeholders", {"num_placeholders": 2}), "if placeholders")
    ck(S("Text. P.S. thanks", "detectable_content:postscript", {"postscript_marker": "P.S."}), "if postscript")
    ck(S('"quoted text"', "startend:quotation", {}), "if quotation")
    ck(S("Sure. Can I get my money back for the classes I missed?", "startend:end_checker", {"end_phrase": "Can I get my money back for the classes I missed?"}), "if end checker")
    ck(S("all lower case words", "change_case:english_lowercase", {}), "if lower")
    ck(not S("Lower Case word", "change_case:english_lowercase", {}), "if lower fail")
    ck(S("ALL UPPER CASE", "change_case:english_capital", {}), "if capital")
    ck(S("ALL UPPER lower", "change_case:capital_word_frequency", {"capital_relation": "less than", "capital_frequency": 3}), "if cap freq")
    p = "Write a poem about the sea."
    ck(S(p + "\n" + p + "\nrest", "combination:repeat_prompt", {"prompt_to_repeat": p}), "if repeat prompt")
    ck(S("first ** six ****** second", "combination:two_responses", {}), "if two responses")
    ck(not S("one response only", "combination:two_responses", {}), "if two responses fail")
    ck(S("this is english text", "language:response_language", {"language": "en"}), "if lang en")
    ck(S("это русский текст", "language:response_language", {"language": "ru"}), "if lang ru")


def main():
    t_letter()
    t_number()
    t_math()
    t_ifeval()
    print("SELFTEST", "OK" if not fails else "FAIL(%d): %s" % (len(fails), ",".join(fails)))
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
