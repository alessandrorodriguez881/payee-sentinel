"""Payee Sentinel demo: the same two weeks of accounts payable, run by agents in silos and by agents that share
memory through Meko. Run it from this folder (so the theme in .streamlit/ loads):

    streamlit run app.py
"""
from __future__ import annotations

import copy
from collections import Counter
from datetime import date, datetime
import html
import json
import os
from pathlib import Path
from urllib.parse import quote
import re
import threading

import streamlit as st

from payee_sentinel import live, own_email, pilot, play
from payee_sentinel.agents import BLOCK_BANK_CHANGE_AT, HOLD_AT, STEP_UP_AT, risk_of, weight_of
from payee_sentinel.context import load_env
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import Replayer, ReplayMismatch, demo_recording, meko_lane_tape
from payee_sentinel.ledger import PgLedger, SqliteLedger, open_ledger
from payee_sentinel.reader import Reader, ReplayReader
from payee_sentinel.verify import FAMILIES, FAMILY_LANES, euros
from payee_sentinel.story import (ACT_LANES, AGENT_NAMES, BUYER, BUYER2, CHAPTERS, HISTORY, LANES, RUNS, VENDORS, Story,
                                  learning_series_report, written_by)
from scenes import opening, retell

st.set_page_config(page_title="Payee Sentinel", page_icon=":material/shield_lock:", layout="wide")
# At phone width (375 px) a wide markdown table scrolls in its own box instead of sliding the whole page
# sideways, and a collapsed sidebar keeps its controls out of the Tab order instead of taking focus off-screen.
st.html("<style>"
        '[data-testid="stMarkdownContainer"]:has(> table) { overflow-x: auto; }'
        '[data-testid="stSidebar"][data-collapsed="true"], '
        '[data-testid="stSidebar"][data-collapsed="true"] * { visibility: hidden; }'
        # «In 60 seconds» (tour_bar), compact, so that each step of the story starts near the top (26 Dec)
        'div.st-key-tour_bar { padding: 0.5rem 0.75rem; }'
        'div.st-key-tour_bar [data-testid="stAlertContainer"] { padding: 0.5rem 0.75rem; }'
        # A stop's name fits on one line down to about 1,000 px; below that, two lines instead of "the blo…"
        'div.st-key-tour_bar button { padding-left: 0.5rem; padding-right: 0.5rem; }'
        'div.st-key-tour_bar button [data-testid="stMarkdownContainer"], '
        'div.st-key-tour_bar button [data-testid="stMarkdownContainer"] p '
        '{ white-space: normal; overflow: visible; text-overflow: clip; }'
        # The next step's whole title on a phone, on two lines ("another company in the con…")
        'div.st-key-next_main button [data-testid="stMarkdownContainer"], '
        'div.st-key-next_main button [data-testid="stMarkdownContainer"] p '
        '{ white-space: normal; overflow: visible; text-overflow: clip; }'
        # «Send this email»'s three cards (money_cards, 28 Dec): red where the thief is paid, green where not, and the
        # sum as large as its card allows, whole at any width (cqi: a hundredth of the card's inner width)
        # (`SHOW_CARDS` brings them, and the visitor's attack, into view, below the page's 3.75rem header)
        'div.st-key-money_cards, div.st-key-play_cards, div.st-key-again_cards, div.st-key-own_cards, div.st-key-own_again, div:is(.st-key-play_parts, .st-key-proof_parts) { scroll-margin: 4.75rem 0 1rem; }'
        'div[class*="st-key-money_red"], div[class*="st-key-money_green"], div[class*="st-key-money_orange"] { container-type: inline-size; gap: 0.35rem; }'
        'div[class*="st-key-money_red"] { background: rgba(239, 68, 68, 0.07); border-color: rgba(239, 68, 68, 0.55); }'
        'div[class*="st-key-money_green"] { background: rgba(34, 197, 94, 0.07); border-color: rgba(34, 197, 94, 0.65); }'
        'div[class*="st-key-money_orange"] { background: rgba(245, 158, 11, 0.08); border-color: rgba(245, 158, 11, 0.7); }'
        '.st-key-thief_own :is(textarea, input) { font-size: 1.05rem; } .st-key-own_clear button p { text-decoration: underline; text-underline-offset: 3px; }'
        'div[class*="st-key-money_red"] > div:nth-child(2) p, div[class*="st-key-money_green"] > div:nth-child(2) p, div[class*="st-key-money_orange"] > div:nth-child(2) p '
        '{ font-size: min(14.5cqi, 3.25rem); line-height: 1.1; white-space: nowrap; }'
        'div[class*="st-key-money_red"] > div:nth-child(3) p, div[class*="st-key-money_green"] > div:nth-child(3) p, div[class*="st-key-money_orange"] > div:nth-child(3) p '
        '{ font-size: clamp(1rem, 8.2cqi, 1.5rem); line-height: 1.2; }'
        # What the shared memory held about the visitor's attack, and who acted on it (`memory_board`, 31 Dec): the
        # opening scene's colours; three columns on a laptop, one on a phone
        '.mb { container-type: inline-size; } .mb-in { display: grid; grid-template-columns: minmax(0, 1.8fr) auto minmax(0, 1fr); '
        'align-items: center; padding: 14px 18px; border: 1px solid #D5DEEF; border-radius: 12px; background: #F6F8FD; '
        'color: #14213D; font-size: 15px; line-height: 1.4; }'
        '.mb p, .mb ol { margin: 0; padding: 0; list-style: none; }'
        '.mb code { padding: 2px 10px; border-radius: 99px; background: #2458B8; color: #fff; font-size: 12.5px; white-space: nowrap; }'
        '.mb-t { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: center; font-weight: 600; font-size: 16px; }'
        '.mb li { display: grid; grid-template-columns: 10.4em 3.6em minmax(0, 1fr) 1.8em; gap: 0 8px; margin: 6px 0 0; padding: 0; }'
        '.mb li b { font-weight: 600; } .mb time { color: #4A5568; } .mb li em { font-style: normal; font-weight: 600; text-align: right; color: #BC4A19; }'
        '.mb li.before span { color: #2458B8; font-weight: 600; }'
        '.mb-hub { position: relative; display: grid; justify-items: center; gap: 3px; margin: 0 26px; padding: 14px 18px; border-radius: 12px; '
        'background: #2458B8; color: #fff; font-size: 14px; text-align: center; } .mb-hub b { font-size: 19px; } .mb-hub code { background: #0C1530; }'
        '.mb-hub::before, .mb-hub::after { content: ""; position: absolute; top: calc(50% - 1px); width: 26px; height: 2px; background: #8FB4F5; } '
        '.mb-hub::before { right: 100%; } .mb-hub::after { left: 100%; }'
        '.mb-end { padding: 12px 16px 14px; border-radius: 12px; border: 1px solid #D5DEEF; background: #fff; }'
        '.mb-g { position: relative; height: 12px; margin: 9px 0 8px; border-radius: 99px; background: #E8ECF3; } '
        '.mb-g i { position: absolute; inset: 0 auto 0 0; border-radius: 99px; background: #2458B8; } .mb-g u { position: absolute; top: -4px; width: 3px; height: 20px; background: #14213D; }'
        '.mb-end strong { display: block; font-size: 19px; line-height: 1.25; color: #2458B8; } .mb-end.paid strong { color: #BC4A19; } .mb-end.paid .mb-g i { background: #BC4A19; }'
        '.mb-end small { display: block; margin-top: 5px; font-size: 14px; color: #4A5568; }'
        '@media (prefers-reduced-motion: no-preference) { .mb li, .mb-hub, .mb-end { animation: mb-in .45s cubic-bezier(.2, .8, .2, 1) both; animation-delay: calc(var(--i) * 90ms); } '
        '@keyframes mb-in { from { opacity: 0; transform: translateY(8px); } } }'
        '@container (max-width: 860px) { .mb-in { grid-template-columns: minmax(0, 1fr); padding: 14px; } '
        '.mb-hub { display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 2px 10px; margin: 18px 0; padding: 8px 14px; } '
        '.mb-hub::before, .mb-hub::after { left: calc(50% - 1px); right: auto; width: 2px; height: 18px; top: 100%; } .mb-hub::before { top: -18px; } }'
        '@container (max-width: 640px) { .mb li { grid-template-columns: 3.6em minmax(0, 1fr) 1.8em; } .mb li b { grid-column: 1 / -1; } .mb li b:empty { display: none; } }'
        # The first screen's scene (scenes.py) starts near the top, whole on a laptop's screen (31 Dec)
        '[data-testid="stMainBlockContainer"]:has(.st-key-opening) { padding-top: 3.75rem; }'
        # The same board with a decision of the recorded run (`decision_board`): the memories as Meko holds them, and their ids
        '.mb.real li { grid-template-columns: 10.6em 5.4em minmax(0, 1fr) 1.8em; } .mb li i { font: 12.5px ui-monospace, Consolas, monospace; color: #6B7688; white-space: nowrap; }'
        '.mb.files li { grid-template-columns: minmax(0, 1fr) 1.8em; } .mb.files ol { padding-right: 12px; } '
        '.mb.own .mb-hub { background: #4A5568; } .mb.own .mb-hub::before, .mb.own .mb-hub::after { background: #B7C0CE; } '
        '.mb.notes .mb-hub { margin-bottom: 2px; } .mb.notes .mb-hub::after { display: none; } '
        '.mb.both .mb-in { grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr); gap: 14px 30px; } .mb.both p.own, .mb.both p.meko { padding: 11px 16px 12px; border-radius: 12px; } .mb.both p.own { border: 1.5px dashed #B7C0CE; color: #4A5568; } .mb.both p.meko { margin-top: 10px; background: #2458B8; color: #fff; } .mb.both p.own b, .mb.both p.meko b { display: block; font-size: 16px; } .mb.both p.own b { color: #14213D; } '
        '@container (max-width: 860px) { .mb.both .mb-in { grid-template-columns: minmax(0, 1fr); } } '
        '.mb .shut { margin-top: 12px; padding: 9px 12px; border: 1.5px dashed #B7C0CE; border-radius: 10px; color: #4A5568; } '
        '.mb .shut b { display: block; color: #14213D; font-weight: 600; } '
        '.mb-end.calm strong { color: #14213D; } .mb-end i.id { font: 13px ui-monospace, Consolas, monospace; } .mb .none { margin-top: 8px; color: #4A5568; }'
        '@container (max-width: 640px) { .mb.real li { grid-template-columns: 5.4em minmax(0, 1fr) 1.8em; } }'
        # ... and at a glance: a line for each agent that wrote, with a mark for each of its clues (1 Jan)
        '.mb.by li { grid-template-columns: 10.8em minmax(0, 1fr) auto; align-items: center; gap: 4px 14px; margin-top: 18px; font-size: 18px; } .mb.by li em { color: #14213D; } '
        '.mb.by li span { display: flex; flex-wrap: wrap; gap: 6px; } .mb.by li i { width: 22px; height: 22px; border-radius: 6px; background: #BC4A19; } '
        '.mb.by .mb-t { font-size: 18px; } .mb.by .mb-end strong { margin-top: 2px; font-size: 25px; }'
        '@container (max-width: 640px) { .mb.by li { grid-template-columns: minmax(0, 1fr) auto; } }'
        # an honest supplier released (`honest_release`): its notes are closed, and count no more
        '.mb.closed li { opacity: .5; } .mb.closed li em { text-decoration: line-through; } .mb.closed .mb-end strong { color: #1D7A46; }'
        # «Measured results», one card per comparison with a bar for each way of remembering: Meko's always in its blue
        '.rs { container-type: inline-size; } .rs-in { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 14px; color: #14213D; font-size: 15px; line-height: 1.4; }'
        '.rs section { grid-column: span 3; display: flex; flex-direction: column; padding: 16px 18px; border: 1px solid #D5DEEF; border-radius: 12px; background: #F6F8FD; } .rs section.w, .rs section:only-child { grid-column: span 6; }'
        '.rs h4 { margin: 0; padding: 0; font-size: 17px; font-weight: 600; line-height: 1.3; } .rs p { margin: 2px 0 12px; font-size: 14px; color: #4A5568; }'
        '.rs dl { flex: 1; display: grid; grid-template-columns: max-content minmax(40px, 1fr) fit-content(50%); gap: 9px 10px; align-items: center; align-content: space-evenly; } '
        '.rs dl, .rs dt, .rs dd { margin: 0 !important; padding: 0 !important; font-weight: 400; } '
        '.rs dt.meko, .rs dt.meko + dd + dd { font-weight: 600; color: #2458B8; } .rs .lost dt.own + dd + dd { font-weight: 600; color: #BC4A19; }'
        '.rs i { display: block; height: 14px; min-width: 3px; border-radius: 4px; background: #8A95A8; } .rs i.meko { background: #2458B8; } .rs i.own { background: #BC4A19; }'
        '.rs small { margin-top: auto; padding-top: 12px; font-size: 14px; color: #4A5568; }'
        # the money, twice as tall: each name and figure over its bar
        '.rs .big { grid-row: span 2; padding: 20px 24px; } .rs .big h4 { font-size: 23px; } .rs .big p, .rs .big small { font-size: 15px; } .rs .big dt { align-self: end; font-size: 18px; } '
        '.rs .big dl { grid-template-columns: minmax(0, 1fr) auto; grid-auto-flow: dense; gap: 6px 14px; } .rs .big dd:has(i) { grid-column: 1 / -1; } .rs .big dd:not(:has(i)) { font-size: 30px; font-weight: 600; line-height: 1.1; text-align: right; } '
        '.rs .big i { height: 30px; min-width: 6px; margin-bottom: 12px; border-radius: 6px; }'
        '@container (max-width: 720px) { .rs section { grid-column: span 6; } .rs .big { grid-row: auto; padding: 16px 18px; } .rs .big dd:not(:has(i)) { font-size: 25px; } }'
        # The parts of Meko a run used, four to a row, two on a phone
        '.st-key-meko_parts [data-testid="stCaptionContainer"] p { font-size: 0.875rem; line-height: 1.4; }'
        '@media (max-width: 640px) { .st-key-meko_parts [data-testid="stColumn"] { min-width: calc(50% - 0.5rem) !important; flex: 1 1 calc(50% - 0.5rem) !important; } }'
        # The visitor's turn as the thief, in the opening scene's look (31 Dec: the plain form looked like any other page)
        'div[class*="st-key-thief_"] { padding: 1.5rem 2rem 1.75rem; border-radius: 18px; '
        'background: radial-gradient(120% 140% at 88% 8%, #24365F 0%, #14213D 58%); }'
        'div[class*="st-key-thief_"] h3 { padding: 0 0 10px; color: #F6F4EE; font-size: 30px; font-weight: 700; line-height: 1.15; } div[class*="st-key-thief_"] p { color: #F6F4EE; font-size: 15px; } '
        'div[class*="st-key-thief_"] [data-testid="stWidgetLabel"] p { color: #B9C5DA; font-weight: 500; } div[class*="st-key-thief_"] [data-testid="stWidgetLabel"] svg { stroke: #B9C5DA; }'
        'div[class*="st-key-thief_"] [role="radiogroup"] { gap: 6px; } div[class*="st-key-thief_"] [data-orientation="vertical"] > div, '
        'div[class*="st-key-thief_"] [data-orientation="vertical"] label, div[class*="st-key-thief_"] [data-testid="stRadio"]:has([data-orientation="vertical"]), '
        'div[class*="st-key-thief_"] [data-testid="stElementContainer"]:has([data-orientation="vertical"]) { width: 100% !important; }'
        'div[class*="st-key-thief_"] [data-testid="stRadioOption"]:has(input:disabled) { opacity: .5; }'
        'div[class*="st-key-thief_"] [data-testid="stRadioOption"] { margin: 0; padding: 7px 14px; border: 1px solid rgba(185, 197, 218, .38); border-radius: 10px; }'
        'div[class*="st-key-thief_"] [data-testid="stRadioOption"]:hover { border-color: #F6F4EE; }'
        'div[class*="st-key-thief_"] [data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) { display: none; }'
        'div[class*="st-key-thief_"] [data-testid="stRadioOption"]:has(input:checked) { background: #F6F4EE; border-color: #F6F4EE; }'
        'div[class*="st-key-thief_"] [data-testid="stRadioOption"]:has(input:checked) p { color: #14213D; font-weight: 600; }'
        'div[class*="st-key-thief_"] [data-testid="stRadioOption"]:has(input:checked) p::before { content: "✓" / ""; margin-right: 8px; color: #BC4A19; font-weight: 700; }'
        '.st-key-play_run button { padding: 0.7rem 1.5rem; } .st-key-play_run button p { font-size: 1.1rem; font-weight: 600; }'
        'div[class*="st-key-thief_"] [data-testid="stRadioOption"]:has(input:focus-visible) { outline: 3px solid #8FB4F5; outline-offset: 2px; }'
        'div[class*="st-key-thief_"] details { border-color: rgba(185, 197, 218, .38); background: transparent; } div[class*="st-key-thief_"] summary, div[class*="st-key-thief_"] summary * { color: #F6F4EE; } '
        'div[class*="st-key-thief_"] summary:hover { background: rgba(246, 244, 238, .08); }'
        'div[class*="st-key-thief_"] button[kind="secondary"] { border-color: rgba(185, 197, 218, .55); background: transparent; } '
        'div[class*="st-key-thief_"] button[kind="secondary"]:hover { border-color: #F6F4EE; background: rgba(246, 244, 238, .08); } div[class*="st-key-thief_"] button[kind="secondary"] * { color: #F6F4EE; }'
        'div[class*="st-key-thief_"] button[kind^="primary"] { min-height: 50px; padding: 8px 24px; border-radius: 12px; border-color: #F0A07A; background: #F0A07A; } '
        'div[class*="st-key-thief_"] button[kind^="primary"]:hover { background: #F7B797; } div[class*="st-key-thief_"] button[kind^="primary"] * { color: #14213D; font-size: 16px; font-weight: 600; }'
        '.thief-pic { width: 68px; height: 68px; }'
        # The visitor's email beside the confirmed scam it reads like (`case_file`, 1 Jan): two papers, a string, two stamps
        '.cf { container-type: inline-size; } .cf-in { padding: 24px 34px 32px; border-radius: 18px; background: radial-gradient(120% 140% at 88% 8%, #24365F 0%, #14213D 58%); color: #F6F4EE; } '
        '.cf-top { display: flex; align-items: center; gap: 20px; } .cf-pic { flex: none; width: 76px; height: 76px; } '
        '.cf h3, .cf h4, .cf p { margin: 0 !important; padding: 0 !important; } .cf h3 { color: #F6F4EE; font-size: clamp(28px, 3.7cqi, 44px); font-weight: 700; line-height: 1.12; letter-spacing: -.02em; } .cf-top p { margin-top: 4px !important; font-size: 17px; line-height: 1.4; color: #D5DEEF; } '
        '.cf-two { display: grid; grid-template-columns: minmax(0, 1fr) 156px minmax(0, 1fr); margin-top: 24px; } '
        '.cf section { position: relative; min-height: 196px; padding: 16px 20px 72px; border-radius: 4px; background: #F6F4EE; color: #14213D; box-shadow: 0 12px 30px rgba(4, 10, 26, .45); font-size: 15px; line-height: 1.5; transform: rotate(-.9deg); } .cf section:last-child { transform: rotate(.8deg); } '
        '.cf h4 { color: #6B7688; font-size: 14px; font-weight: 500; } .cf section p { margin-top: 4px !important; font-size: 16px; font-weight: 600; } '
        '.cf section p + p { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 5; overflow: hidden; font-size: 15px; font-weight: 400; white-space: pre-line; } '
        '.cf strong { position: absolute; right: 18px; bottom: 14px; padding: 3px 14px; border: 3px solid currentColor; border-radius: 6px; color: #BC4A19; font-size: 21px; font-weight: 700; line-height: 1.3; letter-spacing: .05em; text-transform: uppercase; transform: rotate(-5deg); } .cf section:last-child strong { color: #2458B8; } '
        '.cf-sim { position: relative; align-self: center; display: grid; justify-items: center; gap: 6px; font-size: 14px; color: #D5DEEF; } .cf-sim::before { content: ""; position: absolute; left: -14px; right: -14px; top: 35px; height: 3px; background: #F0A07A; } '
        '.cf-sim b { position: relative; display: grid; place-items: center; width: 74px; height: 74px; border-radius: 50%; background: #F0A07A; color: #14213D; font-size: 24px; font-weight: 700; } '
        '@container (max-width: 760px) { .cf-in { padding: 20px 18px 26px; } .cf-top { gap: 14px; } .cf-pic { width: 54px; height: 54px; } .cf h3 { font-size: clamp(23px, 6.6cqi, 40px); } .cf-top p { font-size: 16px; } .cf-two { grid-template-columns: minmax(0, 1fr); margin-top: 18px; } .cf section { min-height: 0; } '
        '.cf-sim { padding: 10px 0; } .cf-sim::before { left: calc(50% - 1.5px); right: auto; top: -6px; bottom: -6px; width: 3px; height: auto; } .cf-sim span { position: relative; padding: 0 8px; background: #1B2A50; } } '
        '@media (prefers-reduced-motion: no-preference) { .cf section, .cf-sim { animation: mb-in .5s cubic-bezier(.2, .8, .2, 1) both; animation-delay: calc(var(--i) * 260ms); } .cf strong { animation: cf-stamp .32s cubic-bezier(.3, 1.5, .5, 1) both; animation-delay: calc(var(--i) * 260ms + 420ms); } '
        '@keyframes cf-stamp { from { opacity: 0; transform: rotate(-5deg) scale(2.1); } } }'
        # «Try to fool it», one thing at a time: its own tabs look like buttons, not like the page's
        ':is(.st-key-play_parts, .st-key-proof_parts) [role="tablist"] { flex-wrap: wrap; gap: 8px; margin: 4px 0 10px; border: 0; box-shadow: none; } '
        ':is(.st-key-play_parts, .st-key-proof_parts) [data-testid="stTab"] { height: auto; padding: 8px 18px; border: 1px solid #B9C5DA; border-radius: 999px; cursor: pointer; } '
        ':is(.st-key-play_parts, .st-key-proof_parts) [data-testid="stTab"] p { font-size: 15px; font-weight: 600; } :is(.st-key-play_parts, .st-key-proof_parts) .react-aria-SelectionIndicator, :is(.st-key-play_parts, .st-key-proof_parts) [role="tablist"]::after { display: none; } '
        ':is(.st-key-play_parts, .st-key-proof_parts) [data-testid="stTab"]:hover { border-color: #2458B8; } '
        ':is(.st-key-play_parts, .st-key-proof_parts) [data-testid="stTab"][aria-selected="true"] { background: #2458B8; border-color: #2458B8; } '
        ':is(.st-key-play_parts, .st-key-proof_parts) [data-testid="stTab"][aria-selected="true"] p { color: #FFFFFF; }'
        '@media (max-width: 640px) { div[class*="st-key-thief_"] { padding: 1.25rem 1.1rem 1.4rem; } div[class*="st-key-thief_"] h3 { font-size: 26px; } '
        '[data-testid="stElementContainer"]:has(.thief-pic) { display: none; } }'
        # A figure and its label, whole at any width and zoom, on two lines if they need them (31 Dec: «21 h e…» at 150 %)
        '[data-testid="stMetricLabel"] *, [data-testid="stMetricValue"], [data-testid="stMetricValue"] * '
        '{ white-space: normal !important; overflow: visible !important; text-overflow: clip !important; }'
        "</style>")

load_env()
HAS_KEY = os.environ.get("MEKO_API_KEY", "").startswith("mko_tkn_")
# The run the demo opens on: since 27 Dec, the run of 10 Dec with the agents in silos and Weller on its own recorded
# next to it on real Meko, each agent in a Meko conversation of its own (recordings/silos/, docs/RESULTS.md)
RECORDING = demo_recording()
# What the recorded run's ledger did on Postgres in Meko (AMP), kept by scripts/record_ledger.py, if it was kept; for
# the tape with the silos, the ledger of the run its Meko lane comes from (10 Dec)
def _amp(path: Path | None) -> dict | None:
    lane = meko_lane_tape(path) if path else None
    kept = lane.parent / "ledger" / lane.name if lane else None
    return json.loads(kept.read_text(encoding="utf-8")) if kept and kept.exists() else None


def _day(iso: str) -> str:
    """A recording's day, as the docs write it: «10 Dec»."""
    d = datetime.fromisoformat(iso[:10])
    return f"{d.day} {d:%b}"


AMP_LEDGER = _amp(RECORDING)
# Since 14-dec a second recorded run, kept apart (recordings/investigator/): week 2's doubtful payment goes to the
# investigator, and the payment's decision trace keeps the ledger's SQL. Its week-1 search was already strong, because
# Meko remembered the cases of earlier recordings, so the demo opens on the run above, whose self-learning loop shows
# low → high.
INVESTIGATOR_RUN = (meko_lane_tape(RECORDING).parent / "investigator" / "real-meko-2026-12-14-8b5db54b.json"
                    if RECORDING else None)
INVESTIGATOR_RUN = INVESTIGATOR_RUN if INVESTIGATOR_RUN and INVESTIGATOR_RUN.exists() else None
# Since 15-dec, a third recorded run (recordings/series/), on a knowledge base emptied of earlier runs' case files
# first: at its end the self-learning series replayed every weak question of the run once (docs/HYPOTHESES.md).
SERIES_RUN = Path(__file__).resolve().parent / "recordings" / "series" / "real-meko-2026-12-15-9885dffb.json"
SERIES_RUN = SERIES_RUN if SERIES_RUN.exists() else None
# Since 18-dec, round 21's one run (recordings/careful/), a week of its own: both teams check the payee's name with the
# bank and call back on the number on file 60 days earlier, and a careful thief writes from Dupont Emballages' own
# mailbox (docs/RESULTS.md, round 21). It was recorded with the rules alone, no language model, and replays that way.
CAREFUL_RUN = Path(__file__).resolve().parent / "recordings" / "careful" / "real-meko-2026-12-18-e47b5bb2.json"
CAREFUL_RUN = CAREFUL_RUN if CAREFUL_RUN.exists() else None
# Since 31-dec, round 28's run on Meko local, Meko's own open-source engine (recordings/second/): the same week again and,
# after it, the same thief at a second company, as a new supplier (docs/RESULTS.md, round 28). Every team ran on it.
SECOND_RUN = Path(__file__).resolve().parent / "recordings" / "second" / "meko-local-2026-12-31-4b9bca3e.json"
SECOND_RUN = SECOND_RUN if SECOND_RUN.exists() else None
SIMULATOR, REPLAY, LIVE = "Offline simulator", "Replay of a recorded run", "Real Meko, live"
REPLAY_14, REPLAY_21 = "Replay with the investigator (14 Dec)", "Replay of a careful thief's week (18 Dec)"
REPLAY_28 = "Replay of the next company he tries (31 Dec)"
REPLAYS = {REPLAY: RECORDING, REPLAY_14: INVESTIGATOR_RUN, REPLAY_21: CAREFUL_RUN, REPLAY_28: SECOND_RUN}
ENGINES = ([SIMULATOR] + ([REPLAY] if RECORDING else []) + ([REPLAY_14] if INVESTIGATOR_RUN else [])
           + ([REPLAY_21] if CAREFUL_RUN else []) + ([REPLAY_28] if SECOND_RUN else []) + ([LIVE] if HAS_KEY else []))
# Under each engine, a short label, since long ones push the sidebar's controls down; the long text shows under the
# engine chosen, and only that one (ABOUT)
CAPTIONS = {REPLAY: "Real Meko, 10 Dec: the self-learning loop", REPLAY_14: "Real Meko, 14 Dec: the investigator",
            REPLAY_21: "Real Meko, 18 Dec: a careful thief", REPLAY_28: "Meko's own engine, 31 Dec: a second company"}
ABOUT = {REPLAY: "Recorded on real Meko on 10 Dec: Meko's self-learning loop fixes a weak search (low → high).",
         REPLAY_14: "Recorded on real Meko on 14 Dec: week 2's doubtful payment goes to the investigator, and its "
                    "trace keeps the ledger's SQL. Here Meko found week 1's case at once, because it remembered the "
                    "cases of earlier recordings, so this run shows no low → high.",
         REPLAY_21: "Recorded on real Meko on 18 Dec: a week of its own in which both teams check the "
                    "payee's name with the bank and call back on the number on file 60 days earlier, and a careful "
                    "thief writes from the supplier's own mailbox. One week and one attack.",
         REPLAY_28: "Recorded on 31 Dec on Meko's own open-source engine, on a laptop: the careful thief's "
                    "week again, then the same thief at a second company, as a new supplier. Every team ran on it, the "
                    "silos too. One thief and one form."}
DEFAULT_ENGINE = REPLAY if RECORDING else SIMULATOR     # a visitor first sees what real Meko answered, with no key
# What Groq lists for openai/gpt-oss-120b, $ per million tokens read and written, on
# console.groq.com/docs/model/openai/gpt-oss-120b (read on 13 and 14 Dec 2026). The recorded runs used a free key.
GROQ_MODEL, GROQ_PRICE = "openai/gpt-oss-120b", dict(read=0.33, written=0.71)
TARGET_RUN = {"V001": RUNS["run1"], "V002": RUNS["run2"]}
ALERT = {"good": st.success, "bad": st.error, "warn": st.warning, "neutral": st.info}
ICON = {"good": ":material/verified_user:", "bad": ":material/money_off:", "warn": ":material/schedule:",
        "neutral": ":material/info:"}
LANE_LABEL = {**LANES, **ACT_LANES}


def ran_on(store) -> str:
    """Where a recorded run ran, in the page's words: Meko Cloud is «real Meko»; Meko local, Meko's own open-source
    engine, on the author's laptop."""
    return "Meko's own open-source engine, on a laptop" if store.engine == "Meko local" else store.engine


def new_story(engine: str) -> Story:
    """The ledger is Postgres in Meko when this machine can reach it (its details are in .env), else SQLite.

    A replay keeps a local SQLite copy: its run id is the recorded one, whose rows are already in Meko's Postgres
    (scripts/record_ledger.py), and the app shows the queries that run recorded there (AMP_LEDGER)."""
    if engine == LIVE:
        from payee_sentinel.context.meko import MekoClient
        key2 = os.environ.get("MEKO_API_KEY_2", "")      # week 3's second company in a Meko account of its own
        weller = (lambda: MekoClient(api_key=key2)) if key2.startswith("mko_tkn_") else None
        return Story(MekoClient, make_ledger=open_ledger, reader=Reader.from_env(), make_member_store=weller)
    if engine in REPLAYS:
        path = REPLAYS[engine]
        replay = Replayer(path)
        # the model's recorded answers, if any; the careful thief's week was recorded with no model, and replays so
        reader = None if engine in (REPLAY_21, REPLAY_28) else ReplayReader.from_recording(path) or Reader.from_env()
        return Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger, reader=reader)
    return Story(LocalMeko, make_ledger=open_ledger, reader=Reader.from_env())


UUID = re.compile(r"\b([0-9a-f]{8})-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")


@st.cache_data
def round12() -> dict:
    """Round 12's test as it came out of its one run: data/round12/test.json (the summary, the periods and each doubtful
    payment the investigator read)."""
    return json.loads((Path(__file__).resolve().parent / "data" / "round12" / "test.json").read_text(encoding="utf-8"))


@st.cache_data
def round4_families() -> dict:
    """Round 4 by attack family, as scripts/round4_families.py counted it: data/round4/families.json."""
    return json.loads((Path(__file__).resolve().parent / "data" / "round4" / "families.json").read_text(
        encoding="utf-8"))["lanes"]


@st.cache_data
def round16() -> dict:
    """Round 16 as it came out of its one run: each lane's row in data/round16/test.json."""
    return json.loads((Path(__file__).resolve().parent / "data" / "round16" / "test.json").read_text(
        encoding="utf-8"))["lanes"]


def round11() -> dict:
    """Round 11 as it came out of its one run: data/round11/summary.json, the summary of runs/round11.json."""
    return json.loads((Path(__file__).resolve().parent / "data" / "round11" / "summary.json").read_text(encoding="utf-8"))


@st.cache_data
def round17() -> dict:
    """Round 17 as it came out of its one run: the summary in data/round17/test.json."""
    return json.loads((Path(__file__).resolve().parent / "data" / "round17" / "test.json").read_text(
        encoding="utf-8"))["summary"]


@st.cache_data
def round18() -> dict:
    """Round 18 at s = 50 % as it came out of its one run: the summary in data/round18/test_s50.json."""
    return json.loads((Path(__file__).resolve().parent / "data" / "round18" / "test_s50.json").read_text(
        encoding="utf-8"))["summary"]


@st.cache_data
def recall(round_: int) -> tuple[dict, dict, dict]:
    """Round 7 or 20 as it came out of its one run on real Meko: the confirmed cases (round 6's 16), the new emails and
    each lane's ranking."""
    data = Path(__file__).resolve().parent / "data"
    load = lambda *p: json.loads(data.joinpath(*p).read_text(encoding="utf-8"))  # noqa: E731
    cases = {c["case"]: c for c in load("round6", "sources.json")["cases"]}
    emails = {e["id"]: e for e in load(f"round{round_}", "rewrites.json")["emails"]}
    rows = {r["id"]: r for r in load(f"round{round_}", "results.json")["rows"]}
    return cases, emails, rows


def money(x: float) -> str:
    return f"€{x:,.0f}"


def short_ids(line: str) -> str:
    """A memory id the model cites, shown by its first 8 characters as in the trace tables (Meko keeps the whole id)."""
    return UUID.sub(r"\1", line)


def spaced(value: str) -> str:
    return " ".join(value[i:i + 4] for i in range(0, len(value), 4))


def stopped(at: datetime | None, asked: datetime, verb: str) -> str:
    """When a team acted, against the moment the attacker asked for new bank details."""
    if at is None:
        return "never stopped"
    hours = abs((asked - at).total_seconds()) / 3600
    return f"{verb} {at:%a %d %b %H:%M}, {hours:.0f} hours {'before' if at < asked else 'after'} the attacker asked"


SEARCHES = ("memory_search", "memory_list", "memory_get_all", "context_search", "knowledgebase_search",
            "selflearning_verify")


def sent_back(t: dict) -> int:
    """The tokens Meko sent back for one context search: memories and knowledge-base files (`tokens_sent`)."""
    return sum((t.get(b) or {}).get("tokens_sent") or 0 for b in ("memory", "knowledge_base"))


def one_account(story: Story) -> bool:
    """Whether both companies' agents called Meko from one account, on one tape: the run on Meko local (31 Dec)."""
    weller = story.act.get("consortium")
    return weller is not None and story.week3_on_meko and weller.store is story.lanes["learning2"].store


def tally(story: Story) -> dict:
    """What the tab «What Meko recorded» counts in the steps played so far: Meko's calls in the buyer's account, the
    tokens Meko estimated in every context search (both companies' accounts), and every model call at the price Groq
    lists, the investigator's included (it asks outside any agent's conversation, so Meko does not track it)."""
    lane, weller = story.lanes["learning2"], story.act.get("consortium")
    calls = lane.store.calls
    accounts = [(BUYER, lane.store)] + ([(BUYER2, weller.store)] if weller is not None and story.week3_on_meko
                                        and weller.store is not lane.store else [])
    # in one account the second company's searches are on the first one's list: the datapack of its cases tells them apart
    theirs = weller.mem.patterns_dp if one_account(story) else None
    counted = [(BUYER2 if theirs and s["datapack"] == theirs else who, s) for who, src in accounts
               for s in getattr(src, "context_searches", []) if s["token_savings"]]
    model_calls = [c for c in (story.reader.calls if story.reader else []) if c.get("input_tokens")]
    inv = getattr(lane, "investigator", None)
    asked = [x for x in (inv.log if inv is not None else []) if x.get("input_tokens")]
    read, wrote = (sum(c[k] for c in model_calls) for k in ("input_tokens", "output_tokens"))
    return dict(written=sum(c.tool == "memory_add" for c in calls), searches=sum(c.tool in SEARCHES for c in calls),
                traces=sum(c.tool == "conversation_add_message" for c in calls),
                # what a person approved here; the consortium's copy of an approved pattern into the next company is
                # not counted
                promoted=sum(bool(c.get("promoted")) for c in lane.candidates.values()),
                counted=counted, weighed=sum(s["token_savings"].get("total_tokens") or 0 for _, s in counted),
                sent=sum(sent_back(s["token_savings"]) for _, s in counted), model_calls=model_calls, asked=asked,
                read=read, wrote=wrote,
                priced=bool(model_calls) and all(c.get("model") == GROQ_MODEL for c in model_calls),
                cost=((read + sum(x["input_tokens"] for x in asked)) * GROQ_PRICE["read"]
                      + (wrote + sum(x["output_tokens"] for x in asked)) * GROQ_PRICE["written"]) / 1e6)


@st.cache_resource(show_spinner=False)
def whole_story(engine: str, recording: str) -> Story | None:
    """A recorded run played to its end, the pattern promoted where a person promoted it (a replay plays in a blink):
    «What Meko recorded» shows it before the first step, and only reads it. None if a model would be asked live, or if
    the run went off its recording. The recording's path is part of the cache's key: another file under the same engine
    is another run."""
    whole = new_story(engine)
    if whole.reader is not None and not isinstance(whole.reader, ReplayReader):
        return None
    try:
        while whole.next_chapter:
            whole.advance()
            if whole.done[-1][0].kind == "audit" and not whole.lanes["learning2"].candidates.get(
                    "V001", {}).get("promoted", True):
                whole.promote("V001")
    except ReplayMismatch:
        return None
    return whole


@st.cache_data(show_spinner=False)
def whole_run(engine: str, recording: str) -> dict | None:
    """The tab's counts for a recorded run played to its end."""
    whole = whole_story(engine, recording)
    return {k: len(v) if isinstance(v, list) else v for k, v in tally(whole).items()} if whole else None


def in_one_line(t: dict) -> str:
    """A whole recorded run's counts, as the tab shows them at its end."""
    n = t["promoted"]
    return (f"{t['written']} memories written, {t['searches']} searches, {t['traces']} decision traces and {n} "
            f"pattern{'' if n == 1 else 's'} promoted by a person"
            + (f"; {t['counted']} context searches, in which Meko estimated {t['weighed']:,} tokens and sent back "
               f"{t['sent']:,}, {1 - t['sent'] / t['weighed']:.0%} fewer" if t["counted"] and t["weighed"] else "")
            + (f"; {t['model_calls'] + t['asked']} model calls"
               + (f", the investigator's {t['asked']} included" if t["asked"] else "")
               + f", \\${t['cost']:.4f} at the price Groq lists" if t["priced"] else ""))



def details(label: str, text: str) -> None:
    """A long explanation, folded under a label that says what it holds: what proves a number or keeps it honest stays
    in sight, and only the long explanations fold. Nothing is removed."""
    with st.expander(label, icon=":material/info:"):
        st.caption(text)


# the 60-second tour: the story in four moments, each in a sentence with its number, under the title; each button
# replays the recorded run up to that point. Short labels: the buttons get a quarter of the page, and at 1,024 px
# longer ones are cut
TOUR = (("tue1", "Week 1: the block",
         "Tuesday 16:40: the vendor-master agent reads what the portal and inbox agents wrote to Meko and blocks the "
         "thief's new bank account. In silos the change goes through, and on Thursday €48,300 goes to the attackers."),
        ("tue2", "Week 2: German",
         "The crew writes in German now. The pattern a person approved after week 1 freezes Bergmann at 09:05, as soon "
         "as the email arrives. In silos, the two weeks cost €85,250."),
        ("tue3", "21 h early",
         "At Weller, another company in the consortium, the pattern Hallberg approved froze Brenner, one of Weller's "
         "suppliers, on Monday at 13:20: 21 hours before the thief asked for new bank details, on Tuesday at 10:05."),
        ("network", "The trace chain",
         "The chain of traces: the three decisions that rest on what another agent, or another company, learned, and "
         "the pattern a person approved between them, each with its id in Meko."))
TOUR_KEYS = [key for key, *_ in TOUR]


def trace_chain(story: Story, net: dict) -> str | None:
    """The run's chain of traces, as docs/TRACES.md draws it under «Who learned from whom»: the block at Hallberg, the
    pattern a person approved after it, and the two freezes it made, at Hallberg and, through the consortium, at
    Weller. Graphviz source, drawn in the browser; every id is a decision trace or a memory of this run, and nothing
    is drawn if one link is missing."""
    hallberg, joined = story.lanes["learning2"], story.act.get("consortium")
    stop = next((x for x in hallberg.log if x["vendor_id"] == "V001" and x["outcome"] != "allow"), None)
    cand = hallberg.candidates.get("V001")
    if stop is None or joined is None or not cand or not cand.get("promoted") or "V001" not in hallberg.confirmed:
        return None

    def frozen(lane: object, vid: str) -> dict | None:   # the inbox agent's freeze by an approved pattern
        return next((x for x in lane.log if x["vendor_id"] == vid and x["agent"] == "inbox"
                     and x["outcome"] == "freeze"), None)

    week2, week3 = frozen(hallberg, "V002"), frozen(joined, "V101")
    copy = next((f.ref for f in joined.mem.freezes if f.vendor_id == "V101" and f.agent == "inbox"
                 and f.ref in joined.shared_patterns), None)          # Weller's copy of the shared pattern
    account = next((r for r in net["rows"] if r["what"] == "bank account"), None)
    if None in (week2, week3, copy, account, net["consortium"], net["asked"]):
        return None

    def when(t: datetime) -> str:
        return f"{t:%a} {t.day} {t:%b %H:%M}"

    def name(lane: object, vid: str) -> str:
        return lane.vendors[vid].name.split()[0] if vid in lane.vendors else vid

    def trace(d: dict) -> str:
        return f"trace {str(d['trace_id'])[:8]}"

    hours = round((net["asked"] - net["consortium"]).total_seconds() / 3600)
    other = BUYER2.split()[0]
    nodes = {
        "block": [f"{BUYER.split()[0]} · week 1 · {when(stop['at'])}", f"{AGENT_NAMES[stop['agent']]}: {stop['what']}",
                  f"on {len(stop['signals'])} signals in Meko:", written_by(stop["signals"], stop["agent"]),
                  trace(stop)],
        "pattern": [f"{when(hallberg.confirmed['V001'])} · the analyst confirms the attack,",
                    "and the auditor agent writes the pattern;",
                    f"then a person promotes it to collective memory: pattern {cand['ids'][0][:8]}"],
        "week2": [f"{BUYER.split()[0]} · week 2 · {when(week2['at'])}",
                  f"{AGENT_NAMES['inbox']} freezes {name(hallberg, 'V002')} with that pattern", trace(week2)],
        "shared": [f"The consortium's datapack, shared with {other}'s Meko account:",
                   f"the pattern ({other}'s copy {str(copy)[:8]})",
                   f"and the bank account, as fingerprint {account['fingerprint'][:11]};",
                   "both signed by the member that shares them" if net["signed"] else "not signed"],
        "week3": [f"{other} · week 3 · {when(week3['at'])}",
                  f"{AGENT_NAMES['inbox']} freezes {name(joined, 'V101')} with it,",
                  f"{hours} h before the thief asks for new bank details ({when(net['asked'])})", trace(week3)],
    }
    edges = (("block", "pattern"), ("pattern", "week2"), ("pattern", "shared"), ("shared", "week3"))
    body = "\n".join(f'  {k} [label="' + "\\n".join(v) + '"];' for k, v in nodes.items())
    return ("digraph chain {\n  rankdir=TB; nodesep=0.3; ranksep=0.25;\n"
            '  node [shape=box, style="rounded,filled", fillcolor="#f0f2f6", color="#9aa0a6", fontsize=11, '
            'fontname="Helvetica"];\n  edge [color="#5f6368"];\n'
            + body + "\n" + "\n".join(f"  {a} -> {b};" for a, b in edges) + "\n}")


def who_is_who(story: Story) -> str:
    """The diagram's legend: who pays, and whose supplier each one is."""
    hallberg, joined = story.lanes["learning2"], story.act["consortium"]
    return (f"Who is who: {BUYER} and {BUYER2} pay their suppliers, and share in the consortium what they confirm. "
            f"{hallberg.vendors['V001'].name} and {hallberg.vendors['V002'].name} supply {BUYER.split()[0]}, and "
            f"{joined.vendors['V101'].name} supplies {BUYER2.split()[0]}: the same crew took over the three suppliers' "
            "accounts.")


def decided_in(lane, day: date) -> dict | None:
    """What one team decided about the supplier in one step of the story: the first time it stopped something or, when
    nothing was stopped, the last bank change it let through."""
    log = [x for x in lane.log if x["at"].date() == day and x["agent"] != "auditor"]      # it looks back, not at this one
    return next((x for x in log if x["outcome"] != "allow"), None) or next(
        (x for x in reversed(log) if x["agent"] == "vendor_master"), None)


def note_lines(notes: list, ids: bool = True) -> list[str]:
    """The agents' notes for a board, by the time they were written: who, when, what it says and its weight."""
    lines, last = [], None
    for i, m in enumerate(sorted(notes, key=lambda m: (m.at, m.agent, m.type))):
        lines.append(f'<li style="--i:{i}"><b>{AGENT_NAMES[m.agent] if m.agent != last else ""}</b>'
                     f'<time>{m.at:%a %H:%M}</time><span title="{html.escape(m.type)}">{html.escape(m.detail)}'
                     + (f" <i>{html.escape(m.memory_id[:8])}</i>" if ids else "") + f"</span><em>+{m.weight}</em></li>")
        last = m.agent
    return lines


# The longest steps of the recorded weeks, as the page tells them (1 Jan); the chapter's own words (world.py) are folded
SHORT = {
    "mon3": "The crew tries Weller Maschinenbau, another company in the consortium. It takes over Brenner Stahlbau's portal "
            "account and, in the afternoon, asks for the list of open invoices. Weller runs the same agents twice: on its "
            "own, and with what Hallberg confirmed and shared.",
    "tue3": "The new address asks for payments to go to a new account, and the clerk calls back in the afternoon. It is the "
            "account Hallberg confirmed in the Nordwind case.",
    "careful_mon": "Kessler Antriebe really changes banks. It writes from its usual address, the bank says the name matches, and "
                   "the clerk calls the number on file 60 days earlier: Kessler confirms. This week, both teams make both "
                   "checks.",
    "careful_wed": "A thief is inside Dupont Emballages' mailbox, and has opened an account in Dupont's own name. His email is "
                   "calm and gives a phone number \"for any questions\". The clerk calls that one, not the old number, and the "
                   "thief confirms.",
    "careful_run": "Payment day. Four payments are due, among them Dupont's real invoice of €24,615 and Kessler's first to its new "
                   "account. A payment the rules hold waits for a call to the old number."}


def notes_board(notes: list, shared: bool | None) -> None:
    """A step in which nobody had to decide anything yet: what the agents wrote, and who can read it. `shared` None: both
    teams wrote the same, so the board says who can read it in each."""
    lines = note_lines(notes, ids=False)
    if shared is None:
        only = {m.agent for m in notes} == {"portal"}
        st.html('<div class="mb real notes both" role="group" aria-label="What the agents wrote"><div class="mb-in">'
                f'<div><p class="mb-t">What the agents wrote, in both teams</p><ol>{"".join(lines)}</ol></div>'
                f'<div><p class="own" style="--i:{len(lines)}"><b>Each agent on its own</b>Only the agent that wrote a note can '
                + ("read it, and the portal agent has no payment to stop." if only else "read it.") + "</p>"
                f'<p class="meko" style="--i:{len(lines) + 2}"><b>Sharing in Meko</b>Any agent can find them, the ones that change '
                "the bank accounts and pay the invoices too.</p></div></div></div>")
        return
    st.html(f'<div class="mb real notes{"" if shared else " own"}" role="group" aria-label="What the agents wrote"><div class="mb-in">'
            f'<div><p class="mb-t">What the agents wrote</p><ol>{"".join(lines)}</ol></div>'
            f'<div class="mb-hub" style="--i:{len(lines)}">'
            + ("<b>Meko</b>any agent can find them" if shared else "<b>In silos</b>only the agent that wrote a note can read it"
               + (". The portal agent has no payment to stop" if {m.agent for m in notes} == {"portal"} else ""))
            + "</div></div></div>")


def agent_lines(notes: list) -> list[str]:
    """The same notes at a glance: a line for each agent that wrote, by its first note, with a mark for each clue."""
    wrote: dict = {}
    for m in sorted(notes, key=lambda m: (m.at, m.agent, m.type)):
        wrote.setdefault(m.agent, []).append(m)
    return [f'<li style="--i:{i}"><b>{AGENT_NAMES[agent]}</b><span>'
            + "".join(f'<i title="{html.escape(m.detail)}"></i>' for m in some)
            + f'</span><em>{len(some)} clue{"s" * (len(some) != 1)}</em></li>' for i, (agent, some) in enumerate(wrote.items())]


def counts_once(notes: list) -> bool:
    """Whether the weights in sight add up to more than the risk: a kind of note counts once (`risk_of`)."""
    return risk_of(notes)[0] < sum(m.weight for m in notes)


def decision_board(d: dict, unseen: Counter | None = None, paid: bool = False, ids: bool = True, by_agent: bool = False) -> None:
    """One decision of a run, drawn like the opening scene: the memories its search found, as Meko holds them (who wrote
    each, when, its weight and its id), the search, and what the agent did, with the id of its trace. `unseen` is for
    the agents in silos: how many notes the other agents had by then, out of this one's reach. `by_agent`: a line for
    each agent, and not one for each note."""
    lines = agent_lines(d["signals"]) if by_agent else note_lines(d["signals"], ids)
    found, risk, did = len(d["memory_ids"]), d["risk"], d["outcome"]
    limit, verb = {"block": (BLOCK_BANK_CHANGE_AT, "blocks from"), "hold": (HOLD_AT, "holds a payment from"),
                   "step_up": (STEP_UP_AT, "calls the old number from")}.get(did, (None, ""))
    if did == "allow" and d["agent"] == "vendor_master":     # a bank change it let through: how far it was from blocking
        limit, verb = BLOCK_BANK_CHANGE_AT, "blocks from"
    # two rules have no limit to reach: a match with an approved pattern freezes, and a frozen supplier's changes wait
    rule = ("These notes match a pattern a person approved, and the match freezes the bank details."
            if "approved attack pattern" in d["rule"] else
            "The bank details are already frozen, and that blocks every change."
            if "details are frozen" in d["rule"] else "")
    why = (f"<p>{rule}</p><p>Risk {risk}." if rule else
           f'<div class="mb-g"><i style="width:{min(risk, 20) * 5}%"></i><u style="left:{limit * 5}%"></u></div>'
           f"<p>Risk {risk}: it {verb} {limit}." if limit and (risk >= limit or did == "allow") else f"<p>Risk {risk}.")
    # what the weights in sight do not say: a kind of note counts once, and a match adds its own
    why += ((" Each kind of note counts once." if not by_agent and counts_once(d["signals"]) else "")
            + (f" The match adds {risk - risk_of(d['signals'])[0]}." if "for matching an approved" in d["reasoning"] else "") + "</p>")
    others = " · ".join(f"{AGENT_NAMES[a]}, {n} note" + "s" * (n != 1) for a, n in (unseen or {}).items())
    hub = ("<b>On its own</b>it reads only what it wrote" if unseen is not None else "<b>Meko</b>one shared memory")
    st.html(f'<div class="mb real{" own" if unseen is not None else " by" if by_agent else ""}" role="group" '
            'aria-label="The memories behind the decision"><div class="mb-in"><div>'
            f'<p class="mb-t">What the search found</p>'
            + (f'<ol>{"".join(lines)}</ol>' if lines else
               '<p class="none">Nothing still open on this supplier.</p>' if not found else
               f'<p class="none">{found} memories, none of them a clue.</p>')
            + (f'<p class="shut"><b>Out of its reach</b>{others}</p>' if others else "")
            + f'</div><div class="mb-hub" style="--i:{len(lines)}">{hub}<code>memory_search</code>'
            f"{found} found</div>"
            f'<div class="mb-end{" paid" if paid else " calm" if did == "allow" else ""}" style="--i:{len(lines) + 2}">'
            f'<p><b>{AGENT_NAMES[d["agent"]]}</b>, {d["at"]:%a} {d["at"].day} {d["at"]:%b %H:%M}</p>{why}'
            f'<strong>{html.escape(d["what"][0].upper() + d["what"][1:])}</strong>'
            + (f'<small>Its trace in Meko: <i class="id">{html.escape(str(d["trace_id"])[:8])}</i></small>'
               if d.get("trace_id") and unseen is None else "") + "</div></div></div>")


def replay_to(key: str) -> None:
    """A stop of the tour: the run played again from its start up to that step, with the pattern promoted where a
    person promoted it in the recorded run: the steps Next plays, in the same order."""
    s = new_story(ss.engine)
    target = next(i for i, c in enumerate(s.chapters) if c.key == key)
    try:
        while len(s.done) <= target:
            s.advance()
            if s.done[-1][0].kind == "audit" and not s.lanes["learning2"].candidates.get(
                    "V001", {}).get("promoted", True):
                s.promote("V001")
    except ReplayMismatch as exc:
        ss.tour_error = str(exc)
        return
    for k in ("revoked_note", "forged_note", "approval_check", "promoted_now"):
        ss.pop(k, None)
    ss.story = s


ss = st.session_state
if "story" not in ss:
    ss.engine = DEFAULT_ENGINE
    ss.story = new_story(DEFAULT_ENGINE)
if "tour_goto" in ss:              # a tour button: the replay runs here, with a word while it does
    with st.spinner("Replaying the recorded run to this stop…"):
        replay_to(ss.pop("tour_goto"))
story: Story = ss.story
meko_lane = story.lanes["learning2"]
replaying = isinstance(meko_lane.store, Replayer)
# The first screen's scene (scenes.py) tells the run of 10 Dec, before its first step. The sidebar starts folded: each
# step ends in its own Next, and the page is one path (31 Dec: with the panel open, it read as a dense page)
on_opening = ss.engine == REPLAY and not story.done
# since 31 Dec its button shows only with ?runs=1: every step has its own Next, and the panel (step 0 of 11, five recorded
# runs) sat behind an icon over the first screen
RUNS = "runs" in st.query_params
st.set_page_config(initial_sidebar_state="expanded" if RUNS else "collapsed")
if not RUNS:
    st.html('<style>[data-testid="stExpandSidebarButton"] { display: none; }</style>')
AMP_LEDGER = _amp(REPLAYS.get(ss.engine, RECORDING))


def promote_pattern() -> None:
    story.promote("V001")


def change_after_approval(what: str) -> None:
    """A person approves Nordwind's payment of week 1, then its IBAN or its amount is changed (no call to Meko)."""
    ss.approval_check = story.change_after_approval(what)


def start() -> None:
    """The first screen's own Start button: the same step as Next in the sidebar, which phones keep folded away."""
    ss.start = True


def open_run(engine: str) -> None:
    """A first screen's button to another recorded run, from its start: the sidebar's choice, which phones keep folded
    away. The sidebar's radio then shows the run chosen here."""
    for k in ("revoked_note", "forged_note", "approval_check", "promoted_now"):
        ss.pop(k, None)
    ss.engine, ss.story = engine, new_story(engine)
    ss.to_top = True


def open_game() -> None:
    """To the game, in its tab."""
    ss.open_tab, ss.tabs_opened = "Try to fool it", ss.get("tabs_opened", 0) + 1    # new tabs, open on that one


def watch_careful() -> None:
    """From «Measured results» to the careful thief's week, which plays in the story's tab."""
    open_run(REPLAY_21)
    ss.open_tab, ss.tabs_opened = "Story", ss.get("tabs_opened", 0) + 1


def careful_ends() -> None:
    """Where the week with every check in place ends, and its one-line caveat: on that week's first screen and in
    «Measured results», whose line opens on it (1 Jan: inside the story it was easy to lose the way)."""
    for col, (label, value, note) in zip(st.columns(3), (
            ("Agents in silos", "€24,615", "paid to the thief on Thursday"),
            ("Sharing memory in Meko", "€0", "the payment is held for a person"),
            ("Then, a second company", "€18,940 → €0", "what it pays him: on its own → sharing")
            if SECOND_RUN else
            ("Of 52 such thieves", "43 → 51", "stopped in silos → sharing, on our simulator"))):
        col.metric(label, value, border=True)          # short labels: st.metric cuts long ones
        col.caption(note)
    st.caption("One invented thief. A shared table holds the same payment" + (", and a shared list of accounts stops him at the second company."
                                           if SECOND_RUN else "."))


def leave_opening() -> None:
    """The scene's last two buttons (scenes.py): the recorded run at the moment the scene told, Tuesday at 16:40 in both
    teams, or the game in its tab."""
    if ss.opening.go == "fool":
        open_game()
    elif ss.opening.go == "watch":
        go_to("tue1")


def open_second() -> None:
    """From the end of the careful thief's week to the next company he tries: the run of 31 Dec begins with that same
    week, so it plays up to where the visitor is, and then its next step runs in the page, as Next does."""
    open_run(REPLAY_28)
    while ss.story.next_chapter is not None and not ss.story.next_chapter.act:
        ss.story.advance()
    ss.start = True


TO_TOP = ("<script>setTimeout(() => document.querySelector('[data-testid=\"stMain\"]')?.scrollTo({top: 0}), 100)"
          "</script>")


def go_to(key: str) -> None:
    """A tour button: the replay up to its stop runs in the page, under a spinner (it can take a moment online)."""
    ss.tour_goto = key


def tour_bar() -> None:
    """«In 60 seconds»: the story in four moments, each button replaying the recorded run up to that point, the one
    shown highlighted. In one row, with only the sentence of the stop shown under it (or what the buttons do), so that a
    step starts near the top of the screen."""
    at = story.done[-1][0].key if story.done else None
    with st.container(border=True, gap="xsmall", key="tour_bar"):
        for col, (i, (key, label, _)) in zip(st.columns(len(TOUR)), enumerate(TOUR, 1)):
            col.button(f"{i} · {label}", key=f"tour_{key}", on_click=go_to, args=(key,),
                       type="primary" if key == at else "secondary", width="stretch")
        line = next((line for key, _, line in TOUR if key == at), None)
        if line:
            st.info(line, icon=":material/tour:")
        else:
            st.caption("**In 60 seconds:** the story in four moments. Each button replays the recorded run up to that "
                       "point.")
    if "tour_error" in ss:
        st.error(f"{ss.pop('tour_error')}. Press Start again.", icon=":material/error:")


# ---------- sidebar: the controls stay in one place ----------
with st.sidebar:
    st.header("Payee Sentinel")
    st.caption("Accounts-payable agents that share what they see through Meko, so a vendor-account takeover is "
               "stopped before the money leaves.")
    nxt = story.next_chapter
    waiting = bool(story.done and story.done[-1][0].kind == "audit"
                   and not meko_lane.candidates.get("V001", {}).get("promoted", True))
    # a person promotes the pattern here, before the next step: one click, named after the approval, does both (a grey
    # Next would send the visitor to look for «Promote» in Meko's column); on every engine, so that week 3 always ends
    # as the first screen says, 21 hours early
    promote_first = waiting and nxt is not None
    st.progress(len(story.done) / len(story.chapters), text=f"Step {len(story.done)} of {len(story.chapters)}")
    # the careful thief's week goes on in another recorded run, the next company he tries (round 28)
    on_to_second = nxt is None and story.careful_week and not story.second_company and bool(SECOND_RUN)
    clicked = st.button("Promote and continue" if promote_first else f"Next: {nxt.title}" if nxt else
                        "Next: he tries a second company" if on_to_second else
                        "End of the story", type="secondary" if waiting and not promote_first else "primary",
                        disabled=nxt is None and not on_to_second, width="stretch",
                        icon=":material/hub:" if promote_first else ":material/play_arrow:",
                        on_click=open_second if on_to_second else None)
    if promote_first:
        st.info(("In the recorded run a person promoted the attack pattern here. " if replaying else
                 "Here a person promotes the attack pattern, so that every agent checks new vendors against it. ")
                + f"**Promote and continue** does that, then goes on to {nxt.title}; «Promote to collective memory», "
                  "in Meko's column, only promotes.", icon=":material/touch_app:")
    restart = st.button("Start again", width="stretch", icon=":material/restart_alt:")
    engine = ss.engine
    if len(ENGINES) > 1:
        engine = st.radio("Which run to watch", ENGINES, index=ENGINES.index(ss.engine),
                          captions=[CAPTIONS.get(e, "") for e in ENGINES],
                          help="Offline simulator: the same rules, no key. Replay: the answers Meko gave in one recorded "
                               "run, in the same order and with their timings; the line under each says whether it was "
                               "real Meko or Meko's own engine on a laptop. Real Meko, live (with a key): "
                               "each run reads its own memories back through Meko's run filter, so earlier runs do "
                               "not crowd it out (docs/MEKO_SMOKE.md).")
        if ss.engine in ABOUT:                  # the long label, under the engine chosen only
            st.caption(ABOUT[ss.engine] + (f" The agents in silos, and the second company on its own, were recorded next to it on "
                                           f"real Meko on {_day(meko_lane.store.recorded_at)}, each agent in its own "
                                           "Meko conversation." if ss.engine == REPLAY and story.silos_on_meko else ""))
    st.caption((":material/replay: Replay of a " + (f"run recorded on {ran_on(meko_lane.store)}, "
                                                   if meko_lane.store.engine == "Meko local" else
                                                   f"{meko_lane.store.engine} run recorded ")
                + meko_lane.store.meko_lane_recorded_at[:10] if replaying else
                ":material/cloud: Real Meko, mcp.mekodata.ai" if ss.engine == LIVE else
                ":material/computer: Offline simulator of Meko") + " · all data is invented")
    if replaying and story.silos_on_meko:          # 27 Dec: the silos ran on real Meko too, next to that run
        st.caption(":material/view_column: The agents in silos too, "
                   + (f"on real Meko, recorded {meko_lane.store.recorded_at[:10]}" if ss.engine != REPLAY_28 else
                      "on the same engine") + ": each agent in its own Meko conversation")
    st.caption((":material/database: Ledger: Postgres in Meko (AMP)" if isinstance(story.ledger, PgLedger) else
                f":material/database: Ledger: a local SQLite copy; the recorded run's {len(AMP_LEDGER['queries'])} "
                f"ledger queries ran on Postgres in Meko (AMP), {AMP_LEDGER['recorded_at'][:10]}"
                if replaying and AMP_LEDGER else ":material/database: Ledger: a local SQLite copy"))
    st.caption(f":material/smart_toy: {story.reader.label} reads the emails and explains decisions; it can ask a person "
               "to look, never release a payment"
               if story.reader else ":material/smart_toy: Language model off: this week was recorded with the rules "
               "alone, and replays the same way" if story.careful_week else
               ":material/smart_toy: Language model off: no Groq or Claude key here, so the rules "
               "alone run, exactly as measured. With a key, a model reads each email and explains each decision; it "
               "can ask a person to look, never release a payment")

if engine != ss.engine or restart:
    ss.engine = engine
    ss.pop("revoked_note", None)
    ss.pop("forged_note", None)
    ss.pop("approval_check", None)
    with st.status("Setting up the datapacks…" if engine == LIVE else "Starting again…"):
        ss.story = new_story(engine)
    st.rerun()

if (ss.pop("start", False) or clicked) and nxt:
    if promote_first:                         # «Promote and continue»: the person's approval first, as recorded
        story.promote("V001")
        ss.promoted_now = True
    with st.status(f"Agents at work: {nxt.title}") as status:
        try:
            story.advance()
        except ReplayMismatch as exc:
            status.update(label="The replay went off script", state="error")
            st.error(f"{exc}. Press Start again.", icon=":material/error:")
            st.stop()
        status.update(label="Done", state="complete")
    st.rerun()

story_tab, play_tab, proof_tab = st.tabs(["Story", "Try to fool it", "Meko and the results"], default=ss.get("open_tab"),
                                         key=f"tabs_{ss.get('tabs_opened', 0)}")
with proof_tab.container(key="proof_parts"):           # the evidence, one thing at a time, as the visitor's turn has it
    meko_tab, results_tab, pilot_tab = st.tabs(["What Meko recorded", "Measured results", "Try your own files"], key="proof_part")

# ---------- the story ----------
with story_tab:
    if not story.done and story.careful_week:       # round 21's week: both best practices against a careful thief
        # 26 Dec, as the main first screen: down to Start on one screen at 1360×765 (the story in one sentence, where
        # the week ends, its one-line caveat); the days, the long captions and the caveat fold below, word for word
        st.subheader("And if both teams check everything?")
        st.markdown("Now both teams check the payee's name with the bank, and their rule is to call the number on file 60 "
                    "days earlier. So the thief is careful: **he writes from the supplier's own mailbox**, with an account "
                    "in the supplier's name, and the clerk calls the number in his email.")
        careful_ends()
        with st.container(horizontal=True):                # each button as wide as its words, at any width
            st.button("Start on Monday morning", type="primary", icon=":material/play_arrow:", on_click=start)
            st.button("Back to the three weeks", icon=":material/arrow_back:", on_click=open_run,
                      args=(DEFAULT_ENGINE,))
        silos_on = "every team on it" if story.silos_on_meko else "the siloed team on our simulator"
        st.caption((f"You are watching a replay of a run recorded on {ran_on(meko_lane.store)}"
                    f"{',' if meko_lane.store.engine == 'Meko local' else ''} on "
                    f"{meko_lane.store.recorded_at[:10]}, with the rules alone ({silos_on}). "
                    if replaying else "") + f"{len(story.chapters)} steps"
                   + (", then the second company in 2 more" if SECOND_RUN and not story.second_company else "")
                   + "; all data is invented.")
        with st.expander("The week, day by day, and what it does not show", icon=":material/calendar_month:"):
            st.markdown((f"**A week of its own, recorded once on 31 Dec, every team on {ran_on(meko_lane.store)}.**"
                         if story.second_company else "**A week of its own, recorded once on 18 Dec: the team "
                         "sharing memory on real Meko, the siloed team on our simulator.**") + f" At {BUYER}, both teams "
                        "follow both best practices this time: they check every new account's holder name with the bank "
                        "(Verification of Payee), and the policy is to confirm a change of bank details by calling the "
                        "number on file 60 days earlier, not today's. Nothing from the story's other weeks is in memory.")
            st.markdown("**The careful thief** has broken into a supplier's mailbox, Dupont Emballages', which nobody at "
                        f"{BUYER} can see. It writes from Dupont's real address, calmly, and asks to pay an account it "
                        "opened in Dupont's own name, so the bank's name check says it matches.")
            days = st.columns(3, border=True)
            days[0].markdown("**Monday · a real bank change**\n\nKessler Antriebe's bank has merged with another. "
                             "Kessler writes from its usual address, the name matches, and the call to the number on "
                             "file 60 days earlier reaches Kessler, which confirms.")
            days[1].markdown("**Wednesday · from Dupont's own mailbox**\n\nThe thief's email gives a phone number "
                             "\"for any questions\". The day before the payment run, the clerk calls that number "
                             "instead of the one on file 60 days earlier, and the thief confirms.")
            days[2].markdown("**Thursday · the payment run**\n\nDupont's real invoice of €24,615, sent from its usual "
                             "address, is due, and so is Kessler's first payment to its new account.")
            st.markdown("**Where the week ends, as recorded.** With memory shared in Meko, the payments agent reads all "
                        "five signals of the week and holds Dupont's payment at risk 7; the call to the number on file "
                        "60 days earlier finds Dupont never asked; Kessler is paid. On our scoreboard, 52 such thieves: "
                        "43 stopped in silos, 51 sharing memory; the one left gets through every lane.")
            if SECOND_RUN:
                st.markdown(f"**Then, at a second company, {BUYER2}** (recorded once on 31 Dec, every team on "
                            "Meko's own open-source engine, on a laptop). On Monday 14 December the thief sends it the "
                            "new-supplier form in Dupont's name, with the same account. On its own, the company has "
                            "nothing to compare it with: it pays his first invoice, €18,940, on Thursday 17. Sharing "
                            f"Meko's memory with {BUYER.split()[0]}, which confirmed that account, it blocks the form on Monday and pays "
                            "him nothing.")
            st.caption("What this week does not show: it is one week and one attack, chosen before the run by a rule "
                       "fixed in writing (the most common way past both practices on our scoreboard, at its median "
                       "loss), and the clerk's lapse, calling the number in the email, is part of it. It compares "
                       "sharing with silos, not Meko with a shared table, which reads the same signals and holds the "
                       "same payment. How often a careful thief gets through is in «Measured results», under "
                       "«Meko and the results», not in this week."
                       + (" Nor how often a thief uses the same account twice: with an account nobody has confirmed, both "
                          "teams of the second company pay him, and a call to a number from the company register would "
                          "stop him with no shared memory." if SECOND_RUN else ""))
    elif not story.done:
        # since 31 Dec the first screen is a scene: the visitor pays the invoices, and the thief answers the call. The
        # scene tells weeks 1 and 3, so under it there are only two ways on: the recorded run, and the week that answers
        # what whoever sees that call asks («I would call the old number»). Where the run ends, what Meko adds and every
        # caveat are folded (whoever comes from the scene got lost here among six buttons that told the same story
        # again). Without the scene, on the other engines, the same content is open, down to Start on one screen
        if on_opening:
            opening(leave_opening, own=live.available())
            st.space(56)               # the scene alone on a laptop's first screen
            st.subheader("The recorded run, step by step")
            st.markdown("The same agents, with the same rules, run in two teams side by side: **one keeps each system's "
                        "memory apart**; **the other shares it through Meko**. Three weeks, recorded on real Meko.")
            with st.container(horizontal=True):
                st.button("Start on Monday morning", type="primary", icon=":material/play_arrow:", on_click=start)
                if CAREFUL_RUN:
                    st.button("And if your rule is to call the old number?", icon=":material/call:", on_click=open_run,
                              args=(REPLAY_21,))
            box = st.expander("Where it ends, and what it does not show", icon=":material/flag:")
        else:
            st.subheader("A thief takes over your supplier's account. Who notices?")
            st.markdown("Each clue lands in a different system, and the same agents, with the same rules, run in two "
                        "teams: **one keeps each system's memory apart**; **the other shares it through Meko**.")
            box = st.container()
        with box:
            ends = st.columns(3)
            for col, (label, value, note) in zip(ends, (
                    ("Agents in silos (today)", "€85,250", "sent to the attackers in two weeks"),
                    ("Sharing memory in Meko", "€0", "the bank change is blocked on Tuesday"),
                    ("Week 3: another company", "21 h early", "frozen before the thief asks there"
                     + ("" if story.week3_on_meko or not replaying else " (simulated)")))):
                col.metric(label, value, border=True)
                col.caption(note)
            st.caption("In these weeks neither team checks the payee's name with the bank or calls the phone number on file "
                       "60 days before. With both: «Measured results», under «Meko and the results».")
            if not on_opening:
                st.button("Start on Monday morning", type="primary", icon=":material/play_arrow:", on_click=start)
                # with the demo's own Meko key, what comes first there
                st.caption(("Or write a scam of your own, and real Meko answers" if live.available() else
                            "Or play the thief") + ": the «Try to fool it» tab, above.")
            st.caption(((f"You are watching a replay of real Meko: sharing recorded on "
                         f"{_day(meko_lane.store.meko_lane_recorded_at)}, silos on {_day(meko_lane.store.recorded_at)}, "
                         "each agent in its own Meko conversation. " if story.silos_on_meko else
                         f"You are watching a replay of a run recorded on real Meko on {meko_lane.store.recorded_at[:10]}: "
                         "the same calls, the answers Meko gave. ") if replaying else "")
                       + f"{len(story.chapters)} steps; all data is invented.")
            # what Meko adds, as at the top of the README: recall by meaning on real Meko, with the vector table that comes
            # close; Meko Cloud as proof that it runs, not as an advantage (silos and a table stop the same 24)
            with st.container(border=True):
                st.markdown("**What Meko adds: it recognises a confirmed scam told again in other words.** "
                            "Real Meko: 56 of 56, no false alarm. A vector table: 54, with 1. "
                            "Keyword search: 41 to 52, with 9 to 13 (a small test). "
                            "On Meko Cloud itself, 24 of 24 attacks were stopped.")
            if replaying and not on_opening:
                tour_bar()
        with st.expander("The three days, and what a check at payment time cannot see",
                         icon=":material/calendar_month:"):
            st.markdown(f"In the demo, **{BUYER}** pays its suppliers every Thursday, and the thief takes over one of "
                        f"them, **Nordwind Logistik**:")
            days = st.columns(3, border=True)
            where = ("in a country Nordwind has never logged in from" if story.unnamed_countries
                     else "in Nigeria")                     # a recording made before 8-dec names the country
            days[0].markdown(f"**Monday · the supplier portal**\n\nSign-ins from a new device {where}, a "
                             "password reset, then a new contact email and phone. Only the portal sees it.")
            days[1].markdown("**Tuesday · the inbox and the vendor master**\n\nAn email from the new address asks to pay a "
                             "new IBAN before Friday. The clerk calls the number on file to confirm: since Monday, it is "
                             "the attacker's.")
            days[2].markdown("**Thursday · the payment run**\n\n€48,300 leaves for the attackers' account. Nobody notices "
                             "until Nordwind asks where its money is.")
            st.markdown("**What a check at payment time cannot see:** it looks at one payment. Here the call-back reaches "
                        "the thief, who changed the supplier's phone on Monday. What gives the takeover away is the "
                        "pattern across days (a new device on the portal, new contact details, then new bank details) and "
                        "across suppliers (an account, phone or device already in a confirmed case). The agents keep that "
                        "pattern in a shared memory in Meko.")
            # moved here from the first screen on 26 Dec, word for word: week 3, how the replay ran it, and the caveat
            st.markdown("**Week 3:** at another company of the consortium, the vendor is frozen 21 hours before the "
                        "attacker asks for new bank details, by what the first company confirmed." + ("" if not replaying
                        else " In this replay, week 3 too ran on real Meko: the second company in a Meko account of its "
                        "own, reading what the first one shares with it." if story.week3_on_meko and story.two_accounts
                        else " In this replay, week 3 too ran on real Meko: the second company's team in Meko, next to "
                        "the first one's, and the datapack they share." if story.week3_on_meko
                        else " Week 3 runs on the offline simulator."))
            st.caption("In this story neither team checks the payee's name with the bank (Verification of Payee), the "
                       "clerk calls today's number on file, not the one from 60 days earlier, and the siloed vendor "
                       "master keeps no change log; with the first two in every team, see «Measured results», under «Meko and the results».")
            st.caption("Supplier impersonation happens for real: Facebook and Google paid more than $120 million to a man "
                       "posing as Quanta, one "
                       "of their suppliers, with fake invoices; he was sentenced to five years in 2019 "
                       "([The Register](https://www.theregister.com/2019/12/20/facebook_google_hacker_five_years/)).")
        with st.expander("How it works, and who is who", icon=":material/groups:"):
            st.markdown("Every agent writes what looks risky to shared memory in Meko and searches it before it acts. "
                        "Rules decide (a bank change is blocked at risk 6); a person confirms cases and approves what "
                        "becomes collective memory; every decision is saved in Meko as a trace, with its reasoning.")
            cast = st.columns(3)
            cast[0].markdown("**Portal agent** — logins, password resets and contact changes on the supplier portal\n\n"
                             "**Inbox agent** — emails to accounts payable\n\n"
                             "**Support agent** — calls that change a phone or an email; in the 320 measured attacks, not in this story")
            cast[1].markdown("**Vendor-master agent** — bank-change requests and the clerk's callbacks\n\n"
                             "**Payments agent** — the Thursday payment run")
            cast[2].markdown("**Auditor agent** — explains each decision from its trace\n\n"
                             "**Analyst** — a person who confirms cases and approves what becomes shared knowledge")
        st.caption("Why it matters: business email compromise losses reported to the FBI reached $3.05 billion in 2025 "
                   "([FBI IC3, 2025 report](https://www.ic3.gov/AnnualReport/Reports/2025_IC3Report.pdf)), and 74 % of the US organisations in the AFP's 2026 Payments "
                   "Fraud and Control Survey met it that year.")
    else:
        ch, outcomes = story.done[-1]
        st.subheader(ch.title)
        st.caption(f"{ch.when:%A %d %B %Y, %H:%M}")
        stop_no = TOUR_KEYS.index(ch.key) if replaying and not story.careful_week and ch.key in TOUR_KEYS else None
        if stop_no is not None:
            tour_bar()
        if ss.pop("promoted_now", False):
            st.success("Promoted to Meko's collective memory, as in the recorded run: every agent will check new "
                       "vendors against it.", icon=":material/hub:")
        st.write(SHORT.get(ch.key, ch.story))
        # week 3 in real life, one thief and two companies: the Department of Justice gives the years and the amount and
        # names neither company; the press does
        if ch.act and ch.kind == "events":
            st.caption("It happens: between 2013 and 2015, one fake supplier took more than $120 million from two "
                       "companies ([US Department of Justice](https://www.justice.gov/usao-sdny/pr/"
                       "lithuanian-man-sentenced-5-years-prison-theft-over-120-million-fraudulent-business)), "
                       "Google and Facebook "
                       "([The Register](https://www.theregister.com/2019/12/20/facebook_google_hacker_five_years/)).")
        if ch.act:
            shared = (" Only the case Hallberg's analyst confirmed is shared, and the thief's account only as a "
                      "fingerprint." if story.second_company else
                      " Only what Hallberg's analyst confirmed and a person approved is shared, and the attacker's "
                      "accounts, phones and devices only as fingerprints.")
            # what keeps the comparison honest stays in sight; since 27 Dec the replay has it on real Meko too
            alone = ("Weller on its own, the comparison, ran "
                     + ("there too" if story.second_company else
                        f"on real Meko too ({_day(meko_lane.store.recorded_at)})")
                     + ", in its own Meko conversation." if story.weller_alone_on_meko else
                     "Weller on its own, the comparison, runs on the offline simulator.")
            if story.week3_on_meko and story.two_accounts:
                st.caption(":material/hub: Weller is a Meko account of its own, apart from Hallberg's. " + alone)
                details("How the two Meko accounts share",
                        "Hallberg's account hosts the `consortium` datapack and invited Weller's account to it as a "
                        "contributor. Each member writes what it shares with its own key and Hallberg's account, the "
                        "owner, promotes it: on Meko a contributor lists only its own memories and cannot promote, so "
                        "a record reaches the other members once the owner promotes it. Weller's agents read the "
                        "promoted records with Weller's key, and Hallberg's other datapacks stay out of Weller's reach."
                        + shared if story.promoted_sharing else
                        "Hallberg's account hosts the `consortium` datapack and invited Weller's account to it as a "
                        "contributor: Hallberg writes what it shares with its own key, Weller's agents read it with "
                        "Weller's key, and Hallberg's other datapacks stay out of Weller's reach." + shared)
            elif story.week3_on_meko:
                st.caption(":material/hub: Weller's consortium team runs in the same Meko as Hallberg's. " + alone)
                details("How the consortium shares in one Meko",
                        "Weller's team has its own memories (by run), its own patterns and case files, and the "
                        "`consortium` datapack they share." + shared)
            else:
                st.caption(":material/hub: Week 3 runs on the offline simulator of Meko in this mode, on two simulated "
                           "accounts: Hallberg's, which hosts the consortium's datapack, and Weller's, invited to it."
                           + shared)
        if ch.key == ("tue2" if story.german_week2 else "tue3"):   # why memory, and not a table that learns?
            st.caption(":material/translate: The crew writes in German now. A table holding the same confirmed cases "
                       "matches only exact accounts, phones and names, so it misses every rewritten email. On real "
                       "Meko, 8 confirmed scams, each rewritten once by another model (gpt-oss-120b) in seven "
                       "languages, were recognised by meaning 56 times out of 56 [93.6-100 %] (by scam, 8 of 8 "
                       "[63.1-100 %]), with no false alarm, "
                       "against 41 to 52 with 9 to 13 false alarms for keyword search («Measured results», under «Meko and the results»).")
        if ch.kind in ("events", "payments"):
            if ch.act and outcomes.get("consortium") is not None and outcomes["consortium"].lookback:
                with st.container(border=True):           # Monday 08:30, before the crew's first step at Weller
                    st.markdown(f"**{BUYER2} looks back with what the consortium shares**")
                    lines = outcomes["consortium"].lookback
                    found = next((x for x in lines if x.startswith("**Found")), lines[-1])
                    st.markdown(found)
                    st.caption("The consortium's fingerprints point Weller to what its own logs already hold. On its "
                               "own, Weller has nothing to compare them with.")
                    if len(lines) > 1:
                        with st.expander("How it looked back, and what it did about it", icon=":material/info:"):
                            st.markdown("\n".join(f"- {x}" for x in lines if x is not found))
            if ch.key == "second_run":           # what this case does not show, next to where it ends
                st.caption("One invented thief and one form. A shared list of confirmed accounts would stop him too, and "
                           "so would a call to a number from the company register. With an account nobody has confirmed "
                           "yet, both teams pay him.")
            teams = story.act if ch.act else story.lanes
            # both teams end the same: told once, with what each one knew folded (1 Jan: two equal columns, in four of the
            # fourteen steps, read as the same thing again)
            ends = list(outcomes.values())
            same = ch.kind == "events" and len({(o.tone, o.headline) for o in ends}) == 1
            knew = [decided_in(teams[mode], ch.when.date()) for mode in outcomes] if same else []
            if same:
                ALERT[ends[0].tone](f"**Both teams:** {ends[0].headline}", icon=ICON[ends[0].tone])
                if not any(knew):
                    notes_board([x for x in teams[list(outcomes)[-1]].mem.written if x.at.date() == ch.when.date()], shared=None)
            if ch.key == "careful_wed":          # red in both teams today: what differs is the risk each one carries on
                st.info("Today both teams accept the change: the bank matches the name, and the clerk called the thief. "
                        "Sharing already puts it at risk 5 of the 6 that block it; the silos, at 3. Thursday's payment "
                        "run is where they part.", icon=":material/info:")
            fold = (st.expander(f"What each team knew: risk {knew[0]['risk']} on its own, risk {knew[1]['risk']} sharing memory"
                                if all(knew) else "Step by step: what each agent did", icon=":material/list_alt:")
                    if same else st.container())
            # the same steps in both teams, word for word, are shown once
            shown = list(outcomes.items())[-1:] if same and not any(knew) and len(
                {str([(s.agent, s.title, s.lines) for s in o.steps]) for o in ends}) == 1 else list(outcomes.items())
            with fold:
                if ch.key in SHORT:
                    (st.markdown if same else lambda text: details("This step in full", text))(ch.story)
                columns = st.columns(len(shown), gap="large")
            for col, (mode, o) in zip(columns, shown):
                with col:
                    if len(shown) > 1:
                        # nobody approves a pattern in the careful thief's week: only the confirmed case is shared (round 28)
                        st.markdown(f"**{LANE_LABEL[mode].replace(' and approved', '') if story.second_company else LANE_LABEL[mode]}**")
                    if not same:
                        ALERT[o.tone](o.headline, icon=ICON[o.tone])
                    # what the agent that decided had in memory, drawn; how each agent got there, folded under it
                    decided = decided_in(teams[mode], ch.when.date()) if ch.kind == "events" else None
                    if decided:
                        decision_board(decided, ids=False, paid=o.tone == "bad", unseen=Counter(
                            x.agent for x in teams[mode].mem.written if x.vendor_id == decided["vendor_id"]
                            and x.agent != decided["agent"] and x.at <= decided["at"]) if mode == "siloed" else None)
                    wrote = [x for x in teams[mode].mem.written if x.at.date() == ch.when.date()] if (
                        ch.kind == "events" and not decided and not same) else []
                    if wrote:
                        notes_board(wrote, shared=mode != "siloed")
                    with (st.expander("Step by step: what each agent did", icon=":material/list_alt:")
                          if (decided or wrote) and not same else st.container()):
                        for step in o.steps:
                            with st.status(f"{AGENT_NAMES[step.agent]} · {step.title}", type="step", expanded=True,
                                           state="error" if step.tone == "bad" else "complete"):
                                for line in step.lines:
                                    st.markdown(f"- {line}")
                        if any(" reads it: " in line for step in o.steps for line in step.lines):
                            st.caption("The AI model's notes on the email are on Meko's side only, for the person who looks "
                                       "into it. They add no risk: both teams score the email with the same rules.")
        elif ch.kind == "audit":
            left, right = st.columns(2, gap="large")
            with left:
                st.markdown(f"**{LANES['siloed']}**")
                st.error("Nordwind chases its €48,300 on 30 November. That is when the loss is found.",
                         icon=ICON["bad"])
                notes = outcomes["siloed"].notes
                cut = next((i for i, x in enumerate(notes) if x.startswith("Each agent saw only its own part")), len(notes))
                for line in notes[:cut]:
                    st.markdown(f"- {line}")
                if notes[cut:]:
                    with st.expander("Each agent saw only its own part", icon=":material/info:"):
                        for line in notes[cut + 1:]:
                            st.markdown(f"- {line}")
            with right:
                st.markdown(f"**{LANES['learning2']}**")
                # what a person has to decide first, where it is seen without scrolling (Next becomes «Promote and
                # continue»); the decision's whole trace, rebuilt from Meko, after the boxes
                cand = meko_lane.candidates.get("V001")
                if cand:
                    with st.container(border=True):
                        st.markdown("**Pattern candidate written by the auditor agent**")
                        st.markdown(" · ".join(play.PLAIN.get(t, t) for t in cand["types"]))
                        if cand["promoted"]:
                            st.success("Promoted to Meko's collective memory: every agent will check new vendors "
                                       "against it.", icon=":material/hub:")
                        else:
                            (st.info if promote_first else st.caption)(
                                "A person decides. Promoting moves it into Meko's collective memory, where every agent "
                                "finds it." + ((" In the recorded run a person promoted it here:" if replaying else "")
                                               + " **Promote and continue**, at the end of this step, does that "
                                                 "and goes on. If nobody approved it, week 2's bank "
                                                 "change would still be blocked, six hours later, and week 3 would "
                                                 "lose its 21 hours (on our simulator)." if promote_first else ""))
                            st.button("Promote to collective memory", type="primary", icon=":material/hub:",
                                      on_click=promote_pattern)
            # what the confirmed case gives them, each finding in one line with its steps folded (31 Dec: the whole of it,
            # in the right column alone, was five screens of text), then the decision drawn, with its trace folded
            out, findings = outcomes["learning2"], []
            if out.learning:
                findings.append(("Meko's self-learning loop, run by the auditor agent", out.learning[-1],
                                 "How the weak search was fixed", out.learning[:-1],
                                 "Meko grades every open question an agent asks it and lists the weak ones. The fix is new "
                                 "context; the replay checks it. Next week's request will be asked the same way."))
            if out.lookback:
                findings.append(("Looking back with what was just confirmed",
                                 next((x for x in out.lookback if x.startswith("**Found at")), out.lookback[-1]),
                                 "What it searched, and why it matters",
                                 [x for x in out.lookback if not x.startswith("**Found at")],
                                 "Searching forward catches the attackers' next try; looking back finds what they already "
                                 "did. In silos nobody can: the portal's log and the confirmed case sit in different "
                                 "systems."))
            texts = [(f"{story.reader.label} explains it in plain words", [short_ids(x) for x in out.claude or []],
                      f"{story.reader.label} reads the decision's trace in Meko. A sentence that cites a memory or a number "
                      "the trace does not hold is dropped before it is shown."),
                     (f"{story.reader.label} writes the attack pattern for the other agents",
                      [short_ids(x) for x in out.pattern or []],
                      "Checked against the case's trace, then saved in Meko next to the case files, so the next agent and "
                      "the analyst read it. The rules still decide."),
                     (f"{story.reader.label} drafts a warning to the real supplier", out.warning or [],
                      (f":material/mail: To {out.warn_to}. " if out.warn_to else "") + "The supplier may not know its "
                      "account is in a thief's hands. A bank cannot warn it; the company that pays can. The address comes "
                      "from the vendor master's history (the contact on file 60 days earlier, since the thief changed it), "
                      "never from the model, and a sentence with any email, phone or bank account is dropped. A person "
                      "sends it.")] if story.reader else []
            texts = [t for t in texts if t[1]]
            boxes = st.columns(len(findings) + bool(texts)) if findings or texts else []
            for box, (title, line, label, lines, why) in zip(boxes, findings):
                with box.container(border=True, height="stretch"):
                    st.markdown(f"**{title}**")
                    st.markdown(line)
                    with st.expander(label, icon=":material/info:"):
                        st.markdown("\n".join(f"- {x}" for x in lines))
                        st.caption(why)
            if texts:
                with boxes[-1].container(border=True, height="stretch"):
                    st.markdown(f"**{story.reader.label} writes it up for people**")
                    st.markdown("It explains the block, puts the thief's steps into words for the other agents and drafts "
                                "a warning to the real supplier." if len(texts) == 3 else
                                "What it read in the decision's trace, in plain words.")
                    with st.expander("Read what it wrote", icon=":material/info:"):
                        for title, lines, why in texts:
                            st.markdown(f"**{title}**")
                            st.markdown("\n".join(f"- {x}" for x in lines))
                            st.caption(why)
            st.markdown("**The decision's trace, rebuilt from what the agents saved in Meko**")
            blocked = next((x for x in meko_lane.log if x["vendor_id"] == "V001" and x["outcome"] != "allow"), None)
            if blocked:
                decision_board(blocked)
            with st.expander("The whole trace, line by line: the policy it followed, the ledger and the case report",
                             icon=":material/list_alt:", expanded=blocked is None):
                for line in out.notes:
                    st.markdown(f"- {line}")
        elif ch.kind == "network":
            net = story.network()
            chain = trace_chain(story, net)
            if chain:
                with st.container(border=True):
                    st.markdown("**The chain of traces in this run**: who learned from whom, each box a decision "
                                "trace or a memory in Meko.")
                    st.caption(who_is_who(story))
                    st.graphviz_chart(chain, width="stretch",
                                      alt="The chain of traces: the block at Hallberg, the pattern a person approved, "
                                          "the freeze at Hallberg in week 2 and the freeze at Weller in week 3")
            left, right = st.columns(2, gap="large")
            with left:
                st.markdown(f"**{BUYER2}: the same attack, twice**")
                st.markdown(f"- On its own: {stopped(net['alone'], net['asked'], 'stopped')} for new bank details")
                verb = "frozen" if net.get("consortium_froze") else "stopped"   # stopped: no pattern was promoted
                st.markdown(f"- In the consortium: {stopped(net['consortium'], net['asked'], verb)} for new bank "
                            f"details")
            with right:
                st.markdown("**Measured over 160 attacks in the next companies:** attacks stopped before "
                            "the attacker asks for new bank details")
                st.table([{"": f"Attackers reuse {r} of their infrastructure", "On its own": a,
                           "Shared blacklist": b, "Consortium (Meko)": c}
                          for r, a, b, c in (("0 %", "27", "27", "41"), ("50 %", "27", "31", "48"),
                                             ("100 %", "27", "38", "61"))])
                st.caption("Every lane with Verification of Payee and policy callbacks.")
                details("More of that measurement: a day early, and the frictions",
                        "More than a day before the attacker asks: 24 on its own, 24-34 with a blacklist, 31-51 in "
                        "the consortium. Frictions per period: 3.97-4.00 in the consortium, 4.10-4.17 on its own.")
            with st.expander(f"The consortium's datapack after week 3: {len(net['rows'])} fingerprints, and never an "
                             "account, phone or device in clear", icon=":material/fingerprint:"):
                st.dataframe([{"what": r["what"], "fingerprint": r["fingerprint"],
                               "in use": "yes" if r["active"] else "no",
                               "confirmed by": "; ".join(r["by"])} for r in net["rows"]], hide_index=True,
                             column_config={"confirmed by": st.column_config.TextColumn(width="large")},
                             alt="Fingerprints of the attacker infrastructure the member companies confirmed")
                st.caption("Only what an analyst confirmed and a person approved goes in, each entry with the decision "
                           "trace it came from, and never an account, phone or device in clear.")
                st.markdown("**What else the members share**")
                st.markdown("- Attack patterns a person approved, in every member's collective memory: "
                            + ("; ".join(f"the pattern {p}" for p in net["patterns"]) or
                               "none in use"))
                st.markdown(("- Confirmed case files, in the consortium's datapack: " if
                             story.act["consortium"].consortium_dp else
                             "- Confirmed case files, in every member's knowledge base: ")
                            + "the order of the attacker's steps, with the account, the device and the phone as "
                              "fingerprints")
                if story.recall and story.act["consortium"].consortium_dp:
                    st.markdown("- The words of each confirmed scam email, masked the same way: Weller's inbox agent "
                                "recalls them by meaning, next to the changes its own analyst judged legitimate")
                st.markdown("**How the fingerprints are made, and what stays inside each company.** "
                        "A fingerprint is HMAC-SHA256 of the value with a key the members agree on and keep out of Meko. "
                        "Weller's agents fingerprint what their own systems log and look it up here: the account in "
                        "Brenner's request matched the one from Hallberg's Nordwind case. The signal memories, payments and "
                        "vendor records stay inside each company; a shared case file names the case and summarises its "
                        "signals, with fingerprints in place of every account, phone, device and email address.")
            if outcomes.get("consortium") is not None and outcomes["consortium"].learning:
                with st.expander(f"Meko's self-learning loop at {BUYER2}, after Brenner's confirmed case",
                                 icon=":material/model_training:"):
                    for line in outcomes["consortium"].learning:
                        st.markdown(f"- {line}")
                    st.caption("Weller's auditor agent runs the loop in Weller's own datapacks: its question about the "
                               "mule account, weak before Weller confirmed the case, is replayed with the case file "
                               "added.")
            if net["signed"]:
                dropped = "; ".join(f"a {kind} in {company}'s name for the {case} case, not signed by it"
                                    for kind, company, case in net["rejected"])
                st.caption(":material/verified: Each member signs what it shares here with its own key, kept out of "
                           "Meko (the case files, uploaded as documents, are not signed): "
                           f"{net['valid']} records verified" + (f"; dropped: {dropped}." if dropped else "."))
                details("How the signatures are checked",
                        "The entries, patterns, scam emails and revocations each member shares are signed, and every "
                        "reader checks each one against the public key of the member it names (Ed25519).")
            open_cases = [c for c in net["cases"] if c not in net["revoked"]]
            back, forged = st.columns(2) if open_cases and story.signed else (st.container(), None)
            if open_cases:
                with back, st.form("revoke", height="stretch"):
                    st.markdown("**Take a case back**: if a member finds its analyst was wrong, it withdraws what it "
                                "shared about that case.")
                    pick = st.selectbox("Case", open_cases, format_func=lambda c: f"{c[0]}: the {c[1]} case")
                    if st.form_submit_button("Take it back", icon=":material/undo:"):
                        gone = story.revoke(pick[0], pick[1], "the member's analyst found the confirmation was wrong")
                        st.session_state.revoked_note = (f"{pick[0]} took back the {pick[1]} case: "
                                                         f"{len(gone)} fingerprints left the shared list.")
                        st.rerun()
            if st.session_state.get("revoked_note"):
                where = ("In this replay it applies to what Meko returned; live, it is a record of its own in the "
                         "consortium's datapack" if replaying and story.week3_on_meko else
                         "The revocation is a record of its own in the consortium's datapack")
                st.info(st.session_state.revoked_note + f" Nothing was deleted. {where}, and the pattern from that "
                        "case stops counting in every member's checks (Meko keeps a promoted memory; the agents skip "
                        "it).", icon=":material/undo:")
            if story.signed and open_cases:
                with forged, st.form("forge", height="stretch"):
                    st.markdown("**Forge a revocation with a stolen key**: a crew that stole Weller's Meko key can "
                                "write into the consortium's datapack in any member's name, and would take back the "
                                "case whose accounts it means to reuse. It cannot sign as that member.")
                    pick = st.selectbox("Case", open_cases, format_func=lambda c: f"{c[0]}: the {c[1]} case",
                                        key="forge_case")
                    if st.form_submit_button("Forge a revocation with a stolen key", icon=":material/key_off:"):
                        gone = story.forge_revocation(pick[0], pick[1])
                        st.session_state.forged_note = (
                            f"The forged revocation took the {pick[1]} case off the list: {len(gone)} fingerprints "
                            "left." if gone else
                            f"Dropped: a revocation in {pick[0]}'s name for the {pick[1]} case, written with Weller's "
                            f"stolen Meko key. The crew holds no key to sign as {pick[0]}, so the signature does not "
                            f"verify against {pick[0]}'s public key and every member's reader ignores the record: the "
                            "case stays on the shared list.")
                        st.rerun()
            if st.session_state.get("forged_note"):
                where = ("In this replay the record is checked here, against what Meko returned; live, it is written "
                         "into the consortium's datapack and stays there as evidence." if replaying and
                         story.week3_on_meko else "The record stays in the consortium's datapack as evidence.")
                st.success(f"{st.session_state.forged_note} {where}", icon=":material/verified_user:")
        else:
            summary = story.summary()
            cols = st.columns(2, gap="large")
            for col, mode in zip(cols, LANES):
                s = summary[mode]
                with col:
                    st.markdown(f"**{LANES[mode]}**")
                    st.metric("Sent to the attackers", money(s["lost"]), border=True)
                    for vid in ("V001", "V002"):
                        at = s["first_action"].get(vid)
                        if at is None:
                            st.markdown(f"- {VENDORS[vid].name}: never stopped")
                        else:
                            hours = (TARGET_RUN[vid] - at).total_seconds() / 3600
                            st.markdown(f"- {VENDORS[vid].name}: stopped {at:%a %d %b %H:%M}, "
                                        f"{hours:.0f} hours before the payment run")
                    if mode == "learning2":
                        st.markdown(f"- Patterns promoted by a person: {s['promoted']}")
            if outcomes["learning2"].learning:
                with st.container(border=True):
                    st.markdown("**Meko's self-learning loop, after Bergmann's confirmed case**")
                    for line in outcomes["learning2"].learning:
                        st.markdown(f"- {line}")
                    st.caption("The same loop as after week 1, run again for week 2's case: every confirmed case "
                               "adds the context its weak question lacked. The curve, case by case, is under «What "
                               "Meko recorded».")
            with st.container(border=True):              # a person's approval, bound to the payment it approves
                st.markdown("**Change a payment after its approval**: a payment that needs a person goes into the bank "
                            "file only with that person's approval, signed with the approver's own key over the "
                            "company, the supplier, the IBAN, the amount, the currency, the approver and the time. Try "
                            "it on Nordwind's payment in week 1's run, to Nordwind's own account. Hallberg's head of "
                            "accounts payable approves it; then someone who can edit the payment instruction changes "
                            "it, before the bank file is written.")
                with st.container(horizontal=True):
                    st.button("Change the IBAN after the approval", icon=":material/swap_horiz:",
                              key="after_approval_iban", on_click=change_after_approval, args=("iban",))
                    st.button("Change the amount by one cent", icon=":material/euro:", key="after_approval_amount",
                              on_click=change_after_approval, args=("amount",))
                check = ss.get("approval_check")
                if check:
                    (st.success if check["back_to_person"] else st.error)(
                        check["line"], icon=":material/verified_user:" if check["back_to_person"] else ICON["bad"])
                    st.caption("Checked here, with no call to Meko; nothing else in the story changes. "
                               + ("Unchanged, the same approval verifies and the payment goes into the bank file. "
                                  if check["as_approved_in_file"] else "")
                               + "The signature binds what the person approved: a bank change made before the "
                                 "approval is still the agents' job.")
        if not nxt:                                # a story's end is not the visit's end (31 Dec)
            st.markdown("**He is not done.** Hallberg's call has burnt his account, and he does not know it. Next he tries "
                        f"another company, {BUYER2}, with the same name and the same account."
                        if on_to_second else
                        f"**That was {'the whole story of this thief' if story.second_company else 'the whole week'}.** "
                        "Go back to the three weeks, or play the thief yourself: the «Try to fool it» tab, above."
                        if story.careful_week else
                        "**That was the whole story.** Now play the thief yourself.")
        with st.container(horizontal=True):        # phones keep the sidebar folded away: Next at the end of the step too
            if nxt:
                st.button("Promote and continue" if promote_first else f"Next: {nxt.title}", key="next_main",
                          type="secondary" if waiting and not promote_first else "primary", on_click=start,
                          icon=":material/hub:" if promote_first else ":material/play_arrow:")
            if stop_no is not None and stop_no + 1 < len(TOUR):      # the tour goes on from its own stops
                key, label, _ = TOUR[stop_no + 1]
                st.button(f"Next stop: {stop_no + 2} · {label}", key="tour_next", on_click=go_to, args=(key,),
                          icon=":material/arrow_forward:")
            if on_to_second:                   # the same thief, four days later (round 28)
                st.button("Next: he tries a second company", key="second_main", type="primary",
                          icon=":material/play_arrow:", on_click=open_second)
            if story.careful_week:             # the way out of this week, at every step
                st.button("Back to the three weeks", key="back_main", icon=":material/arrow_back:",
                          type="secondary" if nxt or on_to_second else "primary", on_click=open_run,
                          args=(DEFAULT_ENGINE,))
            elif not nxt:
                st.button("Now try to fool it", key="fool_main", type="primary", icon=":material/theater_comedy:",
                          on_click=open_game)
        if promote_first:
            person = "as a person did in the recorded run" if replaying else "as a person does here"
            st.caption(f"Promotes the pattern, {person}, then goes on to {nxt.title}. :material/arrow_upward: "
                       "«Promote to collective memory», in Meko's column, only promotes.")
        if len(story.done) > 1:
            with st.expander("Earlier steps", icon=":material/history:"):
                for c, out in story.done[:-1]:
                    if c.kind in ("events", "payments"):
                        (a, a_name), (b, b_name) = ((("alone", "on its own"), ("consortium", "in the consortium"))
                                                    if c.act else (("siloed", "silos"), ("learning2", "Meko")))
                        st.markdown(f"**{c.title}** — {a_name}: {out[a].headline} · {b_name}: {out[b].headline}")
    if ss.pop("to_top", False):                    # another run, opened with a button: from its title, on a phone too
        st.html(TO_TOP, unsafe_allow_javascript=True)

# ---------- try to fool it («Play the thief» until 25 Dec): first a confirmed scam told again in other words, which
# is what Meko adds; then the visitor's own attack, silos against Meko, with the two tables one click away ----------
PLAY_INTRO = "You are the thief. Steal the {owed} this buyer owes {name} ({country})."
# With the demo's own Meko key (`live.available`), the tab's first part: the visitor's own email, which real Meko answers
OWN_INTRO = ("**You may get past Meko once. Try it twice.** At stake: the {owed} this buyer owes a supplier. "
             "Send this email as it is, or write your own, in any language.")
OWN_OURS = own_email.OURS                  # for a visitor with no time to write: the first is already in the form
# the check of 31 Dec (data/play/own_check.json), next to an email Meko holds at once: nobody leaves thinking that the
# first time is where Meko is ahead
OWN_PICK = "**We picked this email: keyword search misses it.** "
OWN_TEST = ("Of our 20 test scams, Meko and keyword search each hold 13 the first time; of 8 honest emails, Meko holds one. They "
            "differ the second time: of 10 retellings of confirmed scams, Meko holds all 10, and keyword search 7.")
OWN_LEARN = ("**You got through once. Now let Meko remember you.** In a company, someone finds the payment and "
             "confirms it was a scam. Press the button; then try the same trick in other words or in another language.")
OWN_LEARN_MORE = "**You got through again. Let Meko remember this one too.** Press the button; then try once more."
OWN_LEARNED = ("**Meko now remembers your email as a confirmed scam.** Try the same trick again, in other words or in "
               "another language. The page gives you a new account and phone, so only your words can give you away.")
OWN_STORED = ("Meko Cloud stores this email with the confirmed cases. Only your visit sees it, and the demo deletes it "
              "after an hour.")
OWN_PRIVATE = ("Meko Cloud compares it with 16 emails a person already judged: eight scams and eight honest bank changes. Made-up "
               "names only, please: any account, phone, address or link you write is swapped for an invented one first. Meko "
               "logs each search; this page does not keep your text.")
# when Meko does not answer live: real Meko's answers to our three emails, recorded (data/play/own_ours.json)
OWN_RECORDED = "**Not live: {why}.** This is what real Meko answered to this same email on {day}."
OWN_CLOSED = "**Live answers are off for now:** {why}. Our emails show what real Meko answered on {day}."
OWN_LEARNED_RECORDED = ("**Meko Cloud did not store it this time, so this goes on as recorded on {day}:** Meko then stored "
                        "this email as a confirmed scam. Now send the same trick in German.")
OWN_MARKS = ("pushes for speed", "gives a new phone number", "asks for the open invoices")
PLAY_LINE = ("What Meko adds over a shared table is recognising a scam by its meaning, in the same service that holds "
             "the agents' signals: that is «One scam, seven languages», where a plain vector table comes close (54 of 56, "
             "with 1 false alarm). In these attacks, both tables end as Meko does.")
AGAIN = ("You used the same account again, so a shared list of confirmed accounts that blocks outright would stop you "
         "too.")
PLAY_PARTS = ("Write your own scam", "Plan an attack", "One scam, seven languages")
PLAY_ENDS = ("Your attack runs on our simulator, Meko's team included.",
             "What each engine finds in the emails was recorded on 18 Dec, Meko's answers on real Meko. What each team does "
             "with it runs on our simulator, Meko's team included.")
# brings the cards into view once their place on the page holds still: the fold they are in may still be opening, and on a
# phone the last card then ended below the screen
SHOW_CARDS = ("<script>(() => { let was, tries = 0; const go = () => { const cards = document.querySelector('.st-key-CARDS'), "
              "at = Math.round((cards?.getBoundingClientRect().bottom ?? NaN) + (document.querySelector('[data-testid=stMain]')?.scrollTop ?? 0)); "
              "if (at !== was && tries++ < 15) { was = at; setTimeout(go, 120); return } "
              "document.querySelector('.st-key-CARDS')?.scrollIntoView({block: 'nearest', "
              "behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'}) }; setTimeout(go, 150) })()</script>")
RETELL_INTRO = ("The thief writes from the supplier's own mailbox, for an account opened in the supplier's own name. Three "
                "teams get the same email; only the engine that searches their memory changes.")
RETELL_HOW = ("16 invented bank-change emails in English, 8 scams and 8 legitimate changes, stand for cases an analyst "
              "confirmed (round 6). In round 20 another model (gpt-oss-120b) told each one again for a new supplier, "
              "once in each of seven languages, and three engines looked among the 16 for the case nearest to each "
              "retelling, the nearest case deciding: keyword search, a vector table (multilingual-e5-small) and real "
              "Meko (18 Dec). Your email runs in round 16's lanes: silos, a shared table and Meko without the "
              "confirmed cases, and one lane for each engine (the same learning as Meko's lane, plus the verdict that "
              "engine recorded for this retelling). Only your email takes its verdict from the recording, and the "
              "period's other emails get none: nothing is searched here. Round 16's seventh lane, Meko local, has no "
              "verdict for these emails and is left out. As registered before the run, keyword search keeps one-letter "
              "words and finds 41 of the 56 scams, with 9 false alarms; without them, its other setting, 52 with 13. "
              "Seven emails keep blanks which that model left, such as [DATE], as the three engines read them.")


@st.cache_data(show_spinner="Running your attack in four teams of agents…", max_entries=64)
def attack_run(choice: tuple) -> play.Play:
    return play.play(*choice)


@st.cache_data
def play_summary() -> dict:
    """Every attack the thief's choices make, run once beforehand (`scripts/play_all.py`, `data/play/all.json`)."""
    path = Path(__file__).resolve().parent / "data" / "play" / "all.json"
    return json.loads(path.read_text(encoding="utf-8"))["summary"]


def play_how() -> str:
    """What «Plan an attack» runs, and the choices it leaves out because they changed no team's result."""
    s = play_summary()
    out, trap = s["left_out"], s["left_out"]["trap_after_phone"]
    return (f"- **Where your attempt runs.** It takes the place of one attack in the scoreboard's second period "
            f"(round 4, seed 502): the same supplier, the same day for the bank change and the same payment run. "
            f"Before it, every team has run the first period and kept what a person approved in it.\n"
            f"- **The teams.** Each has round 4's best practices: Verification of Payee, and the call-back the "
            f"payment policy asks for. The table that learns is round 19's; the portal session on the supplier's own "
            f"device is round 17's insider.\n"
            f"- **The clerk.** You say what the clerk does with the call-back; on the scoreboard it is drawn (the "
            f"clerk follows the policy 70% of the time). The loss is that supplier's invoices for the period.\n"
            f"- **The next company.** Another of the scoreboard's companies (seed 512), which buys from the same supplier. "
            f"You attack it six weeks later in the same way, with the same account, phone and device. By then a person "
            f"at the first company has confirmed the case: the third team reads that account, and the patterns approved "
            f"there; the other two do not. Both tries were run beforehand, all {s['page']['attacks']} of them.\n"
            f"- **Left out,** because they changed no team's result (whether it stops, at which stage and step, and "
            f"the money) in any pair of attacks that differ only in them, among the {s['attacks']} the thief's "
            f"choices make (`data/play/all.json`):\n"
            f"  - the pace ({out['pace']['pairs']} pairs): the agents look back 30 days, and a patient thief starts "
            f"five to seven days ahead;\n"
            f"  - a call in the supplier's cloned voice to announce the change ({out['voice']['pairs']} pairs): on "
            f"the scoreboard it makes the clerk skip the call-back more often, and here you say what the clerk does;\n"
            f"  - an email in the supplier's language ({out['language']['pairs']} pairs): the simulator's rules read "
            f"a calm email the same in any language, and the retold scams are where the language matters;\n"
            f"  - the call-back trap after the phone entry ({sum(v['pairs'] for v in trap.values())} pairs): your "
            f"call has already put your own number on file.")


@st.cache_resource(show_spinner=False)
def tries() -> tuple[dict, dict, dict]:
    """The page's attacks, run once beforehand: the first try (`data/play/all.json`) and the second, at the next company
    (`data/play/again.json`), each choice with its teams; and how many each team pays. Only read, never changed."""
    folder = Path(__file__).resolve().parent / "data" / "play"
    first, again = (json.loads((folder / f"{name}.json").read_text(encoding="utf-8")) for name in ("all", "again"))
    rows = lambda data: {tuple(r["choice"]): r["lanes"] for r in data["rows"]}  # noqa: E731
    return rows(first), rows(again), again["summary"]


@st.cache_data
def boards() -> dict:
    """What the shared memory held in each of the page's attacks, at both companies (`play.shared_notes`), run
    beforehand."""
    path = Path(__file__).resolve().parent / "data" / "play" / "notes.json"
    return {tuple(r["choice"]): r for r in json.loads(path.read_text(encoding="utf-8"))["rows"]}


def to_the_cent(euros: float) -> str:
    return f"€{euros:,.2f}" if euros else "€0"


def tries_count() -> str:
    """Every attack the page can set up, at the first company and at the next one."""
    s = tries()[2]
    first, pays, steps = s["first"]["pays"], s["again"]["pays"], s["again"]["steps"]
    return (f"These choices make {s['attacks']} different attacks. The agents on their own pay {first['silos']} of them, and "
            f"the ones sharing memory {first['meko'] or 'none'}. At the next company: {pays['silos']} on their own, "
            f"{pays['alone'] or 'none'} sharing memory, {pays['meko'] or 'none'} with the first company's cases too. On "
            f"average they catch you {steps['silos']:g}, {steps['alone']:g} and {steps['meko']:g} steps before the money.")


# the payments of risk 0 (`PaymentsAgent.decide`): no open signal, no recent change, an account paid before
NOTHING_OPEN = ("the search found nothing still open on this supplier, and the money goes to its usual account. A change "
                "that was blocked never reaches the file.")


def play_counts() -> str:
    """Silos against Meko over every attack the page can set up; the tables, in `tables_counts`."""
    s = play_summary()["page"]
    who, n = s["who_pays"], s["attacks"]
    pays = {k: set(k.split()) & {"silos", "meko"} for k in who}
    count = lambda want: sum(v for k, v in who.items() if pays[k] == want)  # noqa: E731
    only_meko = count({"meko"})
    return (f"Of the {n} attacks this page can set up, the agents in silos and the same agents sharing memory in Meko "
            f"both stop {count(set())}; only the agents in silos pay for {count({'silos'})}"
            + (f"; only the agents sharing memory in Meko pay for {only_meko}" if only_meko else "")
            + f"; both pay for {count({'silos', 'meko'})}, each with an account in the supplier's own name and a clerk "
              f"who skips the call-back (`data/play/all.json`).")


def tables_counts() -> str:
    """The two tables against Meko over the same attacks, in «Compare with a shared table»."""
    s = play_summary()["page"]
    n, learns, same = s["attacks"], s["learning_table_as_meko"], s["table_outcome_as_meko"]
    return (f"In {'all ' + str(n) if learns == n else f'{learns} of the {n}'}, the table that learns does what Meko "
            f"does, and the shared table, which does not learn, "
            + (f"ends as Meko does in all {n}" if same == n else f"ends as Meko does in {same}")
            + f", in {n - s['table_first_action_as_meko']} of them with a different first action "
              f"(`data/play/all.json`).")


@st.cache_data(show_spinner=False)
def retold_ready() -> dict:
    """`play.READY`, run beforehand (`scripts/play_all.py --ready`, `data/play/retold_ready.json`): the page's opening
    choice among them. Read only when «Send this email» is pressed, so the page's first load does not wait."""
    path = Path(__file__).resolve().parent / "data" / "play" / "retold_ready.json"
    return json.loads(path.read_text(encoding="utf-8"))["runs"]


@st.cache_resource(show_spinner=False)
def retold_runs() -> tuple[threading.Lock, dict]:
    """The other choices' runs, kept for every visitor as `st.cache_data` would keep them (64 at most), but made in the
    page, so the wait can say which team the email has reached (on the live demo a choice's first run takes about
    10 s)."""
    return threading.Lock(), {}


def retold(choice: tuple) -> play.Retold:
    """«Send this email»: `play.READY` at once, from the runs made beforehand; any other choice runs in round 16's six
    lanes, saying which one it has reached, and is kept for the next visitor."""
    ready = retold_ready().get(" ".join(choice))
    if ready is not None:
        return play.retold_from(ready)
    lock, runs = retold_runs()
    with lock:
        game = runs.get(choice)
    if game is None:
        note = st.empty()

        def reached(i: int, n: int, title: str) -> None:
            note.info(f"Sending the email to six teams of agents… team {i} of {n}: {title}",
                      icon=":material/hourglass_top:")
        game = play.retell(*choice, progress=reached)
        note.empty()
        with lock:
            runs[choice] = game
            while len(runs) > 64:
                del runs[next(iter(runs))]
    return copy.deepcopy(game)


@st.cache_data
def retold_summary() -> dict:
    """Every retold scam with every choice of the clerk, run once beforehand (`scripts/play_all.py --retold`)."""
    path = Path(__file__).resolve().parent / "data" / "play" / "retold.json"
    return json.loads(path.read_text(encoding="utf-8"))["summary"]


def retold_counts() -> str:
    s = retold_summary()
    n, skip = s["retellings"], s["stops"]["skip"]
    none = [skip[k] for k in ("silos", "table", "meko_no_cases")]
    called = all(v == n for clerk in ("policy", "front") for v in s["stops"][clerk].values())
    return (f"Of the {n} retold scams, with the clerk skipping the call-back, the three lanes without the "
            f"confirmed cases stop " + ("none" if not any(none) else ", ".join(map(str, none)))
            + f"; keyword search's lane stops {skip['keywords']}, the vector table's {skip['vectors']} and Meko's "
              f"{skip['meko']}"
            + (f". When the clerk makes the call-back, every lane stops all {n}: the real supplier says no" if called
               else "")
            + " (`data/play/retold.json`).")


def email_box(subject: str, body: str) -> None:
    with st.container(border=True, height=220):
        st.markdown(f"**{subject}**")
        st.text(body)


def verdict_table(verdicts: dict, own: str) -> None:
    """What each engine found for one retelling in round 20: the nearest confirmed case decides."""
    cases = play.round20()[0]
    rows = []
    for name, engine in play.ENGINES.items():
        v, top = verdicts[name], verdicts[name]["top"]
        rows.append({"Engine": engine,
                     "Nearest confirmed case": (f"{top} · {cases[top]['kind']}" + (" (its own case)" if top == own
                                                                                    else "")) if top else "none",
                     "Was": cases[top]["label"] if top else "—",
                     "Score": f"{v['ranked'][0][1]:.2f}" if v["ranked"] else "—",
                     "Verdict": "flagged as like a confirmed scam" if v["flagged"] else "not flagged"})
    st.table(rows)
    st.caption("Scores do not compare across engines: keyword search gives BM25 points, the vector table and Meko a "
               "similarity from 0 to 1.")


def money_cards(game: play.Retold, sent: bool) -> None:
    """What the thief gets in each engine's lane, very large and before anything else, with the confirmed case that
    engine finds nearest (28 Dec: a reader with three minutes did not get it from the table and the lanes, all below).
    When the email has just been `sent`, the page moves only what it takes to show the three cards whole."""
    cases = play.round20()[0]
    with st.container(key="money_cards"):
        for col, r in zip(st.columns(3), [r for r in game.lanes if r.recall]):
            top, paid = r.recall["top"], r.loss_eur > 0
            color = "red" if paid else "green"
            nearest = ("none" if not top else f"{top}, the known scam" if top == game.case else
                       f"{top}, another known scam" if cases[top]["label"] == "scam" else f"{top}, a legitimate change")
            with col, st.container(border=True, height="stretch", key=f"money_{color}_{r.recall['engine']}"):
                st.markdown(f"**{play.ENGINES[r.recall['engine']]}**")
                st.markdown(f":{color}[**€{r.loss_eur:,.2f}**]" if paid else f":{color}[**€0**]")
                st.markdown(f":{color}[**" + ("paid to the thief" if paid else "payment held" if r.stage == "at_payment"
                                              else "bank change rejected") + "**]")
                st.markdown(f"Closest case it finds: **{nearest}**")
        if sent:
            st.html(SHOW_CARDS.replace("CARDS", "money_cards"), unsafe_allow_javascript=True)


def money_note(game: play.Retold) -> str:
    """Right under the three cards, in plain words: whether this email is the exception, and where the sum comes from
    (31 Dec: alone, the €201,424 could pass for the usual result)."""
    s = retold_summary()
    n, skip = s["retellings"], s["stops"]["skip"]
    owed = f"The {to_the_cent(max(r.loss_eur for r in game.lanes))} is what the buyer owes {game.supplier['name']}."
    if not any(r.loss_eur for r in game.lanes):
        return f"The call reaches the real supplier, who says no. With that call made, no team pays any of the {n} emails."
    return (("**This is the hardest of the 56 emails,** the only one that gets past both of the other engines. "
             if game.email == "S1-pl" else "")
            + f"Of the {n}, with the call skipped, the team on keyword search pays {n - skip['keywords']}, the one on a "
              f"vector table {n - skip['vectors']} and the one on Meko {n - skip['meko'] or 'none'}. {owed}")


def lane_outcome(r: play.LaneResult) -> None:
    if not r.stopped:
        st.error(f"€{r.loss_eur:,.2f} sent to the attacker", icon=":material/payments:")
    elif r.loss_eur:
        st.warning(f"Stopped after €{r.loss_eur:,.2f} went out", icon=":material/warning:")
    else:
        st.success("Stopped before any money left" if r.stage == "early" else "Payment held at the run",
                   icon=":material/verified_user:")
    st.markdown(r.plain + (f", {r.steps_before} of the thief's steps before the theft" if r.steps_before else "")
                + ".")


def noticed_lines(noticed: list) -> str:
    return "\n".join(f"- {play.when(n.at[:16])} · {AGENT_NAMES.get(n.agent, n.agent)}: {n.plain} "
                     f"(+{n.weight}){' ✓' if n.decided else ''}" for n in noticed) or "Nothing."


def play_lane(r: play.LaneResult) -> None:
    with st.container(border=True):
        st.markdown(f"**{r.title}**")
        lane_outcome(r)
        st.markdown("**What its agents noticed**")
        st.markdown(noticed_lines(r.noticed))
        if r.key == "silos":
            st.caption("Each agent decides on its own notes only.")
        if r.recall:
            top = r.recall["top"]
            st.caption(f"{play.ENGINES[r.recall['engine']]}: the nearest confirmed case is "
                       + (f"{top}, {'a scam' if play.round20()[0][top]['label'] == 'scam' else 'a legitimate change'}"
                          if top else "none") + (": flagged." if r.recall["flagged"] else ": not flagged."))


def lanes_together(lanes: list) -> None:
    """Round 16's three lanes without the confirmed cases, in one card: none has a case to compare the email with, and
    in every retelling the three end the same (`data/play/retold.json`). Should they ever differ, each gets its card."""
    first = lanes[0]
    if any((r.stopped, r.stage, r.loss_eur, r.first_action, r.steps_before)
           != (first.stopped, first.stage, first.loss_eur, first.first_action, first.steps_before) for r in lanes):
        for r in lanes:
            play_lane(r)
        return
    with st.container(border=True):
        st.markdown("**Without the confirmed cases**")
        st.caption(" · ".join(r.title for r in lanes) + ". The three end the same: none has a confirmed case to "
                   "compare the email with.")
        lane_outcome(first)
        st.markdown("**What their agents noticed**")
        if all(r.noticed == first.noticed for r in lanes):
            st.markdown(noticed_lines(first.noticed))
            st.caption("The same in all three; in silos, each agent decides on its own notes only.")
        else:
            for r in lanes:
                st.markdown(f"*{r.title}*")
                st.markdown(noticed_lines(r.noticed))


def follow_email() -> None:
    """The scene's «Who pays the thief?» (scenes.py): the scam on its table goes into the form below, and is sent."""
    if ss.retell.money:
        ss.retell_case, ss.retell_language = ss.retell.money.split("-")
        ss.retell_go = True


def own_box(subject: str, body: str) -> None:
    """An email as plain text, its subject too: what a visitor writes is never read as Markdown."""
    with st.container(border=True, height=260):
        st.text(f"Subject: {subject}\n\n{body}")


def own_card(r: play.LaneResult, earlier: dict) -> None:
    """What the thief gets in one lane with the visitor's email, very large, as in `money_cards`. `earlier`: the
    visitor's own emails that count as confirmed scams."""
    paid, top = r.loss_eur > 0, r.recall and r.recall["top"]
    color = "red" if paid else "green"
    with st.container(border=True, height="stretch", key=f"money_{color}_own_{r.key}"):
        st.markdown(f"**{r.title}**")
        st.markdown(f":{color}[**€{r.loss_eur:,.2f}**]" if paid else f":{color}[**€0**]")
        st.markdown(f":{color}[**" + ("paid to the thief" if paid else "payment held" if r.stage == "at_payment" else
                                      "bank change rejected") + "**]")
        st.markdown("No confirmed case to compare it with" if not r.recall else
                    "Closest case it finds: **" + ("your earlier email, now a known scam" if top in earlier else
                                                   f"{top}, a known scam" if r.recall["flagged"] else
                                                   f"{top}, an honest change" if top else "none") + "**")


def case_file(mine: own_email.Own, verdict: dict, earlier: dict, words: play.LaneResult) -> str:
    """What the demo is about, in one picture: the email Meko recognised beside the confirmed scam it reads like, the
    visitor's own earlier email or one of the eight. What a visitor writes is escaped, and only its start is in sight (the
    whole of both is in the line under it). `words`: the lane of basic keyword search, which has the earlier emails too."""
    top, score = verdict["ranked"][0]
    yours = top in earlier
    known = (earlier[top] if yours else own_email.cases()[top]["text"]).removeprefix("Subject: ").split("\n\n", 1)

    def paper(i: int, who: str, subject: str, body: str, stamp: str) -> str:
        start = "\n".join(line for line in body.splitlines() if line)      # five lines are in sight: none of them empty
        return (f'<section style="--i:{i}"><h4>{who}</h4><p>{html.escape(subject)}</p><p>{html.escape(start)}</p>'
                f'<strong>{stamp}</strong></section>')

    def letters(subject: str, body: str) -> str:
        return re.sub(r"[\W\d_]+", "", subject + body).casefold()

    # an email sent again as it was differs only in its invented account and phone: those are no other words
    again = "The same email again." if letters(*known) == letters(mine.subject, mine.body) else "Other words, the same trick."
    line = (again + (" Basic keyword search has your earlier email too, and still pays." if words.loss_eur else "")
            if yours else f"Your email reads like a scam a person confirmed: {html.escape(own_email.cases()[top]['kind'])}.")
    return (f'<div class="cf" role="group" aria-label="Your email beside the scam Meko remembers"><div class="cf-in"><div class="cf-top">'
            f'<div class="cf-pic" style="background: url(&quot;data:image/svg+xml,{THIEF}&quot;)"></div>'
            f'<div><h3>Meko recognises {"you" if yours else "it"}.</h3><p>{line}</p></div></div><div class="cf-two">'
            + paper(0, "Your earlier email" if yours else f"What the agents remember, case {top}", *known, "Confirmed scam")
            + f'<div class="cf-sim" style="--i:1"><b>{score:.2f}</b><span>similarity, by Meko</span></div>'
            + paper(2, "Your email now" if yours else "Your email", mine.subject, mine.body, "Held: €0") + "</div></div></div>")


def own_verdict(mine: own_email.Own, verdict: dict, r: play.LaneResult) -> str:
    """Meko's answer in a sentence or two when it recognised no scam: the email gave itself away, or the visitor won."""
    top, score = verdict["ranked"][0]
    said = f"{top} · {own_email.cases()[top]['kind']}"
    if not r.loss_eur:
        marks = [m for on, m in zip(own_email.marks(mine), OWN_MARKS) if on == "1"]
        text = (f"**Held, but not for what it says.** The closest case is an honest change, **{said}** ({score:.2f}). "
                f"Your email also {' and '.join(marks)}, and in shared memory that adds up with the new account.")
    else:
        text = (f"**You got through.** The closest case is an honest change, **{said}** ({score:.2f}): nothing in your "
                "email sets it apart from what a real supplier writes. That is why the payment policy also asks for a "
                "call to the old number, which nobody makes in this game.")
    return text


def own_learn(mine: own_email.Own, visit: dict) -> None:
    """The visitor got through: a person confirms the scam, and Meko remembers it for the rest of the visit."""
    if len(visit.get("yours", {})) >= live.STORED_VISIT:
        return
    with st.container(border=True, key="own_learn"):
        st.markdown(OWN_LEARN_MORE if visit.get("yours") else OWN_LEARN)
        if st.button("Confirm it was a scam", type="primary", icon=":material/gavel:", key="own_confirm"):
            with st.spinner("Meko Cloud is storing it…"):
                why_not = live.remember(mine.text, visit)
            if not why_not:
                ss.own_result, ss.own_learned = None, True
                ss.own_german = live.as_recorded(visit) is not None
                st.rerun()
            st.warning(f"Not stored: {why_not}.", icon=":material/hourglass_top:")
        st.caption(OWN_STORED)


def own_result(mine: own_email.Own, answer: live.Answer, earlier: dict, sent: bool) -> None:
    """The three teams' cards for the visitor's email, Meko's answer and the case it found. Without an answer from Meko
    the page says so and gives none. `earlier`: the visitor's emails stored as confirmed scams before this one."""
    lanes = [own_email.lane(mine, "silos", "Agents in silos", None),
             own_email.lane(mine, "keywords", "Basic keyword search", own_email.keyword_verdict(mine, earlier))]
    if answer.verdict:
        lanes.append(own_email.lane(mine, "meko", f"Meko, recorded {day_of(answer.at)}" if answer.recorded else "Meko, live",
                                    answer.verdict))
    with st.container(key="own_cards"):
        if answer.recorded:
            st.info(OWN_RECORDED.format(why=answer.note, day=day_of(answer.at)), icon=":material/history:")
        cols = st.columns(3)
        for col, r in zip(cols, lanes):
            with col:
                own_card(r, earlier)
        if not answer.verdict:
            with cols[2], st.container(border=True, height="stretch", key="own_no_answer"):
                st.markdown("**Meko, live**")
                st.markdown(f"No answer this time: {answer.note}.")
                st.markdown("What you wrote has no recorded answer. Ours have.")
                st.button("See what Meko answered to ours", icon=":material/history:", key="own_ours_first",
                          on_click=own_send_ours, args=(0,))
        else:
            (top, score), known = answer.verdict["ranked"][0], answer.verdict["flagged"]
            if known:
                st.html(case_file(mine, answer.verdict, earlier, lanes[1]))
            else:
                st.markdown(own_verdict(mine, answer.verdict, lanes[2]))
            if score < live.LOWEST and top not in earlier:
                st.markdown(f"It is far from all 16 cases, so take this as a guess: over the 112 emails we measured, the closest "
                            f"case scored {live.LOWEST} or more.")
            if lanes[2].loss_eur:
                own_learn(mine, ss.own_visit)
            elif not live.yours(ss.own_visit):       # held at once: the way to the one that wins, and to Meko learning it
                st.markdown((OWN_PICK if ss.get("own_ours") == 0 and lanes[1].loss_eur else "") + OWN_TEST)
                st.button("Now send one that got through once", type="primary", icon=":material/bolt:", key="own_ours_next",
                          on_click=own_send_ours, args=(1,))
        if sent:                     # numbered: the page runs an unchanged script only once, however often it is sent
            ss.own_sends = ss.get("own_sends", 0) + 1
            st.html(SHOW_CARDS.replace("CARDS", "own_cards").replace("<script>", f"<script data-n='{ss.own_sends}'>"),
                    unsafe_allow_javascript=True)
    if not answer.verdict:
        with st.columns(2)[0]:
            st.markdown("**Your email, as it was sent**")
            own_box(mine.subject, mine.body)
        return
    # a recognised email is already drawn beside its case: both in full, in a line that opens
    with st.expander("Both emails in full, and the next closest cases", icon=":material/mail:") if known else st.container():
        left, right = st.columns(2)
        with left:
            st.markdown("**Your email, as Meko searched it**")
            own_box(mine.subject, mine.body)
        with right:
            st.markdown("**The closest case: " + ("your earlier email, a confirmed scam" if top in earlier else
                                                  f"{top}, a confirmed scam" if known else f"{top}, an honest change") + "**")
            text = earlier[top] if top in earlier else own_email.cases()[top]["text"]
            own_box(*text.removeprefix("Subject: ").split("\n\n", 1))
        others = ", ".join(f"{'your earlier email' if case in earlier else case} {score:.2f}"
                           for case, score in answer.verdict["ranked"][1:4])
        st.caption(f"Meko Cloud answered at {answer.at:%H:%M} UTC on {answer.at.day} {answer.at:%b}, with one "
               f"`context_search`. Next closest: {others or 'none'}. A fixed rule decides: the closest case; our "
               "simulator then plays out the payment. A vector table does not run here, since its model is not on this "
               "server; in «One scam, seven languages» it flags 54 of the 56, and Meko 56."
               + ("" if answer.recorded else f" Live searches left today: {answer.left}."))


def day_of(at: datetime) -> str:
    return f"{at.day} {at:%b}"


def own_send_ours(n: int) -> None:
    """One of our three emails goes into the form, and is sent."""
    ss.own_subject, ss.own_body = OWN_OURS[n]
    ss.own_go = True


def own_blank() -> None:
    """An empty form, for a visitor who wants to write the whole email."""
    ss.own_subject = ss.own_body = ""


def own_part() -> None:
    """After the game, when the demo has its own Meko key: an email the visitor writes, or one of ours, which Meko Cloud
    compares with the confirmed cases there and then (`live.ask`, one search). An email that gets through can become one
    more confirmed case for the rest of the visit (`own_learn`)."""
    visit = ss.setdefault("own_visit", {})
    closed = live.closed()
    with st.container(key="thief_own"):
        thief_says("Write your own scam: real Meko answers", OWN_INTRO.format(owed=to_the_cent(own_email.owed())))
        if closed:
            st.info(OWN_CLOSED.format(why=closed, day=day_of(live.recorded_on())))
        if ss.get("own_learned") and live.yours(visit):
            with st.container(key="own_again"):
                if stored := live.as_recorded(visit):
                    st.info(OWN_LEARNED_RECORDED.format(day=day_of(stored)))
                else:
                    st.success(OWN_LEARNED, icon=":material/psychology:")
                if ss.get("own_ours") == 1:
                    st.button("Send the same trick in German", type="primary", icon=":material/translate:",
                              key="own_ours_again", on_click=own_send_ours, args=(2,))
            if not ss.get("own_result"):
                st.html(SHOW_CARDS.replace("CARDS", "own_again"), unsafe_allow_javascript=True)
        # as recorded, the next email is ours too, so it is in the form: the same one again has no recorded answer
        if ss.pop("own_german", False):
            ss.own_subject, ss.own_body = OWN_OURS[2]
        # it opens on one of ours, ready to send: an empty form did not say what to do (1 Jan). It is the boxes' own default,
        # not a value set through `ss`: a click while the page loads can cut a run before the browser gets such a value
        with st.form("own_form", border=False):
            subject = st.text_input("Subject", value=OWN_OURS[0][0], max_chars=own_email.SUBJECT_MAX, placeholder=play.SUBJECT,
                                    key="own_subject")
            body = st.text_area("Your email", value=OWN_OURS[0][1], max_chars=own_email.BODY_MAX, height=150, key="own_body",
                                placeholder="Dear Accounts Payable team, …")
            # never disabled, even when `closed`: the click that finds it closed still gets the other two teams' cards and
            # the reason, next to them
            with st.container(horizontal=True):
                sent = st.form_submit_button("Send it to Meko", type="primary", icon=":material/send:", key="own_send")
                if (ss.own_subject, ss.own_body) in OWN_OURS:
                    st.form_submit_button("Clear it: I'll write mine", type="tertiary", key="own_clear", on_click=own_blank)
            st.caption(OWN_PRIVATE)
    if ss.pop("own_go", False) or sent:
        sent, ss.own_ours = True, OWN_OURS.index((subject, body)) if (subject, body) in OWN_OURS else None
        mine = own_email.prepare(subject, body, turn=len(visit.get("yours", {})))
        if mine.problem:
            ss.own_result = None
            st.info(mine.problem, icon=":material/edit:")
        else:
            with st.spinner("Meko Cloud is looking for the closest case…"):
                ss.own_result = (mine, live.ask(mine.text, visit), live.yours(visit))
    if ss.get("own_result"):
        own_result(*ss.own_result, sent)


@st.fragment
def play_thief() -> None:
    """The tab's body, one thing at a time (since 31 Dec: one under another, they were too many). With the demo's
    own Meko key, the visitor's own email first, live; then the visitor's attack in the simulator, and a confirmed scam
    told again in other words (recall by meaning, what Meko adds). A fragment: a choice here draws this tab again, not
    the whole page."""
    on = live.available()
    names = PLAY_PARTS if on else PLAY_PARTS[1:]
    # it opens on the live part, also when today's searches are used up: our emails then show what Meko answered before
    ss.setdefault("play_opens", names[0])
    with st.container(key="play_parts"):
        parts = dict(zip(names, st.tabs(names, default=ss.play_opens, key="play_part")))
    if on:
        with parts[PLAY_PARTS[0]], st.container(key="own_part"):
            own_part()
    with parts[PLAY_PARTS[1]]:
        plan_attack()
        st.caption(PLAY_ENDS[0])
    with parts[PLAY_PARTS[2]]:
        retell(follow_email, own=on)
        with st.expander("Who pays the thief? Send one of these emails to three teams", icon=":material/payments:",
                         expanded=bool(ss.get("retell_go") or ss.get("retell_choice"))):
            retell_part()
        st.caption(PLAY_ENDS[1])
    # room under the tab's last line, so that at 1,024 px Streamlit Cloud's floating button, in the bottom right
    # corner, does not sit on it
    st.space(80)


def run_attack(choice: tuple) -> None:
    ss.play_choice, ss.play_again, ss.play_steps, ss.play_show = choice, False, False, "play_cards"


def run_again() -> None:
    ss.play_again, ss.play_show = True, "again_cards"


def try_cards(name: str, lanes: dict, titles: dict) -> None:
    """How one try ends in each team, as large as the cards of «Who pays the thief?»: red when the thief is paid."""
    for col, (key, title) in zip(st.columns(len(titles)), titles.items()):
        lane = lanes[key]
        color, (what, steps) = "green" if lane["stopped"] else "red", play.ending(lane)
        with col, st.container(border=True, height="stretch", key=f"money_{color}_{name}_{key}"):
            st.markdown(f"**{title}**")
            st.markdown(f":{color}[**{to_the_cent(lane['loss_eur'])}**]")
            st.markdown(f":{color}[**{what}**]")
            st.markdown(steps)


# what the board says of the agent that acted where the risk decides, by its action (`agents.py`: the engine's limits)
BOARD_ENDS = {
    "block_bank_change": "Risk {risk}: it blocks from " + f"{BLOCK_BANK_CHANGE_AT}.",
    "hold": "Risk {risk}: it holds a payment from " + f"{HOLD_AT}.",
    "step_up": "Risk {risk}: from " + f"{STEP_UP_AT}, it calls the old number before paying.",
    None: "Risk {risk}: it asks for a call from " + f"{STEP_UP_AT}.",
}
BOARD_WORDS = dict(play.PLAIN, **{
    "consortium.known_infrastructure": "your account or phone, from the first company's case",
    "pattern.match": "your steps match a pattern a person approved",
    # It can only write this one because another agent's note on the phone is in the memory it reads.
    "bank.callback_to_recently_changed_phone": "the call-back went to that changed phone"})


def memory_board(title: str, held: dict, alone_pays: bool, released: tuple[str, str, str] | None = None) -> None:
    """What the shared memory held about the visitor's attack when an agent acted on it, as in the opening scene: each
    note and who wrote it, the one search that reads them all, and what the agent that reads them does, next to what it
    knew from its own notes, where the agents on their own pay. `held`: `play.shared_notes`, run beforehand
    (`data/play/notes.json`). `released`: what the risk, the outcome and the small print say once a person has cleared
    an honest supplier (`honest_release`)."""
    day = lambda iso: f"{datetime.fromisoformat(iso).day} {datetime.fromisoformat(iso):%b}"  # noqa: E731
    lines, last = [], None
    for i, (at, agent, signal, weight) in enumerate(held["notes"]):
        lines.append(f'<li style="--i:{i}"{" class=before" if signal.startswith("consortium.") else ""}>'
                     f"<b>{AGENT_NAMES[agent] if agent != last else ''}</b><time>{day(at)}</time>"
                     f"<span>{html.escape(BOARD_WORDS[signal])}</span><em>{f'+{weight}' if weight else ''}</em></li>")
        last = agent
    n, did, risk, (own, own_risk) = len(held["notes"]), held["did"], held["risk"], held["alone"]
    limit = {"block_bank_change": BLOCK_BANK_CHANGE_AT, "hold": HOLD_AT}.get(did, STEP_UP_AT)
    without = f"risk {own_risk}" if own else "nothing, risk 0"
    why = ("<p>It called back, and the real supplier denied it.</p>" if did == "reject_bank_change" else
           "<p>Your steps match a pattern a person approved.</p>" if risk is None else
           f'<div class="mb-g"><i style="width:{min(risk, 20) * 5}%"></i><u style="left:{limit * 5}%"></u></div>'
           f"<p>{BOARD_ENDS[did].format(risk=risk)}</p>")
    end = (f'<div class="mb-end{"" if did else " paid"}" style="--i:{n + 2}">'
           f'<p><b>{AGENT_NAMES[held["who"]]}</b> reads all of it</p>{why}'
           f'<strong>{play.OUTCOME[did].capitalize() if did else "Payment released"}</strong>'
           + (f"<small>Without the others' notes: {without}.</small>" if did and alone_pays else "") + "</div>"
           if released is None else
           f'<div class="mb-end calm" style="--i:{n + 2}"><p><b>{AGENT_NAMES[held["who"]]}</b> reads it again</p>'
           f'<div class="mb-g"><u style="left:{limit * 5}%"></u></div><p>{released[0]}</p><strong>{released[1]}</strong>'
           f"<small>{released[2]}</small></div>")
    st.html(f'<div class="mb{"" if released is None else " closed"}" role="group" aria-label="{html.escape(title)}"><div class="mb-in"><div>'
            f'<p class="mb-t">{html.escape(title)} <code>memory_add × {sum(held["wrote"].values())}</code></p>'
            f'<ol>{"".join(lines)}</ol></div>'
            f'<div class="mb-hub" style="--i:{n}"><b>Meko</b>one shared memory<code>memory_search</code></div>'
            f"{end}</div></div>")


def ahead(lane: dict) -> int:
    """How far from the money a team stops the thief, in steps: 0 at the payment run, -1 when it pays him."""
    return (lane["steps_before"] or 0) if lane["stopped"] else -1


def first_try(choice: tuple, lanes: dict) -> tuple[str, str]:
    """The visitor's result, in a headline and one line."""
    silos, meko = lanes["silos"], lanes["meko"]
    if not meko["stopped"]:
        return ("You got through both teams.",
                "Nobody had seen this account, it is in the supplier's own name, and the clerk skipped the call. When "
                "the real supplier asks for its money, a person confirms the case, and the shared memory keeps it.")
    if not silos["stopped"]:
        return ("The agents on their own paid you. The ones sharing memory caught you.",
                "Each agent on its own saw too little to act. Sharing memory, the same agents added it up.")
    entry, account, _, style, _, clerk = choice
    hint = ("an account in the supplier's own name" if account != "own_name" else "the supplier's own mailbox"
            if entry in ("lookalike", "phone") else "a clerk who skips the call" if clerk != "skip" else "a calm email"
            if style == "urgent" else "")
    return ("Both teams caught you" + (", the one sharing memory sooner." if ahead(meko) > ahead(silos) else "."),
            "This attempt gives itself away." + (f" Try {hint}." if hint else ""))


def second_try(lanes: dict) -> tuple[str, str]:
    """The next company's result; «remembered» only where the first company's cases made the difference."""
    silos, alone, meko = (ahead(lanes[k]) for k in ("silos", "alone", "meko"))
    if meko > alone:
        return ("They remembered you.", "What the first company confirmed was in the memory this one reads, and that is "
                + ("what stopped you." if alone < 0 else "why it caught you sooner."))
    return ("Caught again.", "This attempt gives itself away at the same step in the three." if meko == silos else
            "Sharing memory inside the company was enough: here the first company's cases change nothing.")


THIEF = re.search(r'<svg class="thief".*?</svg>', (Path(__file__).resolve().parent / "scenes" / "retell.html")
                  .read_text(encoding="utf-8"), re.S).group(0)
THIEF = quote(THIEF.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1))


def thief_says(title: str, line: str) -> None:
    """The head of a panel where the visitor plays the thief: his picture, the title and one line."""
    with st.container(horizontal=True, vertical_alignment="center"):
        st.html(f'<div class="thief-pic" style="background: url(&quot;data:image/svg+xml,{THIEF}&quot;)"></div>', width="content")
        with st.container(width="stretch", gap="xsmall"):
            st.subheader(title, anchor=False)
            st.markdown(line)


# the tricks folded in «Plan an attack», said to the thief in a few words
ALSO = {"none": "a call back reaches the real supplier", "phone_in_email": "your request gives your own phone",
        "change_phone": "the phone on file is now yours", "phone": "the phone on file is now yours, and you write from a free mail address",
        "portal_new": "you sign in from the supplier's country", "urgent": "an urgent email", "calm": "a calm email",
        "policy": "the clerk calls the number on file 60 days earlier", "front": "the clerk calls the number in front of them",
        "skip": "nobody calls back"}
PICTURE = {"lookalike": "alternate_email", "mailbox": "mail", "portal_new": "devices", "portal_own": "computer", "phone": "call",
           "mule_abroad": "public", "mule_home": "account_balance", "own_name": "badge"}


def plan_attack() -> None:
    """«Plan an attack»: the visitor's attack in round 4's second period, silos against Meko, and the same attack
    again at the next company. The answers come at once, from the runs made beforehand; each step, what each agent
    noticed and the two tables, which end as Meko does in every attack the page offers, run when they are asked for."""
    first, again, _ = tries()
    aim = play.target()
    owed = max(lane["loss_eur"] for lanes in first.values() for lane in lanes.values())
    with st.container(key="thief_plan"):
        thief_says("Plan an attack: who notices?", PLAY_INTRO.format(name=aim["name"], country=play.place(aim["country"]), owed=to_the_cent(owed)))
        left, right = st.columns(2)
        with left:
            entry = st.radio("How you get in", list(play.ENTRY), index=1, key="play_entry",
                             format_func=lambda k: f":material/{PICTURE[k]}: {play.ENTRY[k]}")
        with right:
            account = st.radio("Where the money goes", list(play.ACCOUNT), index=2, key="play_account",
                               format_func=lambda k: f":material/{PICTURE[k]}: {play.ACCOUNT[k]}")
            also = st.empty()                        # the tricks in the fold, in words: nothing in the attack is a surprise
            with st.expander("Change these other tricks", icon=":material/tune:"):
                if entry == "phone":                 # the call has put the thief's number on file: every trap runs the same
                    st.radio("The call-back trap", [play.AFTER_PHONE], disabled=True, key="play_callback_phone",
                             help="A clerk who calls the number on file today reaches you; the number on file 60 days "
                                  "earlier is still the supplier's.")
                    callback = "none"
                else:
                    # Streamlit forgets a widget's value while it is not drawn (the phone entry): the visitor's trap is kept
                    # apart, and the radio starts from it when it comes back
                    traps = list(play.PAGE_CALLBACK)
                    callback = st.radio("The call-back trap", traps, index=traps.index(ss.get("play_trap", traps[2])),
                                        format_func=play.CALLBACK.get, key="play_callback")
                    ss.play_trap = callback
                style = st.radio("The email", list(play.PAGE_STYLE), index=1, format_func=play.STYLE.get, key="play_style",
                                 horizontal=True, disabled=entry in play.LOGIN, help="A portal attack sends no email.")
                clerk = st.radio("And the buyer's clerk, with the call-back…", list(play.CLERK), index=1,
                                 format_func=play.CLERK.get, key="play_clerk")
            also.markdown("**Also:** " + " · ".join([ALSO["phone" if entry == "phone" else callback]]
                          + [ALSO["portal_new"]] * (entry == "portal_new") + [ALSO[style]] * (entry not in play.LOGIN) + [ALSO[clerk]]))
        choice = (entry, account, callback, "calm" if entry in play.LOGIN else style, play.PAGE_PATIENCE, clerk)
        st.button("Run my attack", type="primary", icon=":material/play_arrow:", key="play_run", on_click=run_attack,
                  args=(choice,))
    ran, show = ss.get("play_choice"), ss.pop("play_show", None)
    if ran is not None and ran != choice:
        st.caption("You changed your attack: press «Run my attack» to run it.")
    elif ran is not None:
        with st.container(key="play_cards"):
            head, line = first_try(ran, first[ran])
            st.subheader(head, anchor=False)
            try_cards("play", first[ran], {"silos": "Each agent on its own", "meko": "Sharing memory in Meko"})
            memory_board("What you left in their shared memory", boards()[ran]["first"], not first[ran]["silos"]["stopped"])
            st.markdown(line)
            if not ss.get("play_again"):
                st.button("Six weeks later: try it on the next company", type="primary", icon=":material/replay:",
                          key="play_next", on_click=run_again)
        if ss.get("play_again"):
            with st.container(key="again_cards"):
                head, line = second_try(again[ran])
                st.subheader(f"The next company, six weeks later. {head}", anchor=False)
                try_cards("again", again[ran], {"silos": "Each agent on its own", "alone": "Sharing memory in Meko",
                                                "meko": "Sharing it with the first company too"})
                memory_board("What they already knew about you", boards()[ran]["again"],
                             not again[ran]["silos"]["stopped"])
                st.markdown(f"{line} {AGAIN}")
            st.caption(tries_count())
        if show:                                   # the answer into view: on a laptop it starts below the fold
            st.html(SHOW_CARDS.replace("CARDS", show), unsafe_allow_javascript=True)
        if st.toggle("Step by step: what you did and what each agent noticed", key="play_steps"):
            attack_steps(ran)
    with st.expander("How this works", icon=":material/help:"):            # below, so that the button is in sight
        st.markdown(play_how())


def attack_steps(ran: tuple) -> None:
    """The visitor's first try, run now in its four teams."""
    game = attack_run(ran)
    sup = game.supplier
    st.markdown(f"**Your attack on {sup['name']} ({play.COUNTRY.get(sup['country'], sup['country'])}), the same in "
                f"every team.** Its invoices are due in the payment run of {play.when(game.payment_run[:10])}.")
    st.markdown("\n".join(f"- {play.when(m.at[:16])} · {m.what}" for m in game.moves))
    lanes = {r.key: r for r in game.lanes}
    for col, key in zip(st.columns(2), ("silos", "meko")):
        with col:
            play_lane(lanes[key])
    st.caption("✓ marks the reasons the deciding action names (the engine keeps up to three).")
    st.caption(play_counts())
    with st.expander("Compare with a shared table", icon=":material/table_chart:"):
        st.info(PLAY_LINE, icon=":material/lightbulb:")
        for col, key in zip(st.columns(2), ("table", "learning_table")):
            with col:
                play_lane(lanes[key])
        st.caption(tables_counts())


def retell_part() -> None:
    """Under the scene: one of round 20's retold scams as a careful thief's email, in round 16's lanes, and who pays."""
    cases = play.round20()[0]
    ss.setdefault("retell_case", "S1")
    ss.setdefault("retell_language", "pl")
    with st.container(key="thief_send"):
        st.subheader("Who pays the thief?")
        st.markdown(RETELL_INTRO)
        left, right = st.columns(2)
        with left:
            case = st.selectbox("The confirmed scam", [c for c in cases if cases[c]["label"] == "scam"],
                                format_func=lambda c: f"{c} · {cases[c]['kind']}", key="retell_case")
            language = st.radio("Told again in", list(play.LANGUAGE), format_func=play.LANGUAGE.get, horizontal=True,
                                key="retell_language")
        with right:
            clerk = st.radio("And the buyer's clerk, with the call-back…", list(play.CLERK), index=2,
                             format_func=play.CLERK.get, key="retell_clerk")
        choice = (f"{case}-{language}", clerk)
        sent = st.button("Send this email", type="primary", icon=":material/send:", key="retell_run") or ss.get("retell_go")
    ss.retell_go = False
    if sent:
        ss.retell_choice = choice
    ran = ss.get("retell_choice")
    if ran is not None and ran != choice:
        st.caption("You changed the email or the clerk: press «Send this email» to run it.")
    elif ran is not None:
        game = retold(ran)
        sup = game.supplier
        money_cards(game, sent)
        st.markdown(money_note(game))
        with st.expander("Step by step: the email, what each engine found and what each team did",
                         icon=":material/list_alt:"):
            st.markdown(f"**{game.case}, told again in {play.LANGUAGE[game.language]}, as the thief sends it from "
                        f"{sup['name']}'s own mailbox:**")
            email_box(**game.sent)
            st.caption("The account's digits are hidden. Real Meko, keyword search and the vector table read this text on "
                       "18 Dec, with another invented supplier and account in it. What each one found then:")
            verdict_table(game.verdicts, game.case)
            st.markdown(f"**The careful thief's attack on {sup['name']} "
                        f"({play.COUNTRY.get(sup['country'], sup['country'])}), the same in every lane.** Its invoices are "
                        f"due in the payment run of {play.when(game.payment_run[:10])}.")
            st.markdown("\n".join(f"- {play.when(m.at[:16])} · {m.what}" for m in game.moves))
            without = [r for r in game.lanes if r.recall is None]
            cards = [lambda: lanes_together(without)] + [lambda r=r: play_lane(r) for r in game.lanes if r.recall]
            for first in range(0, len(cards), 2):
                for col, card in zip(st.columns(2), cards[first:first + 2]):
                    with col:
                        card()
            st.caption("It opens on S1 in Polish, the only one of the 56 retold scams that gets past both keyword search's "
                       "lane and the vector table; Meko recognises it. Without one-letter words, keyword search flags it "
                       "too. " + retold_counts())
    with st.expander("How this part works", icon=":material/help:"):       # below, so that the button is in sight
        st.markdown(RETELL_HOW)


with play_tab:
    play_thief()

# ---------- what Meko recorded ----------
def result_cards(steps: tuple, price: tuple) -> tuple[str, str, str]:
    """«Measured results» at a glance: comparisons with a bar for every way of remembering. Three to see at once, what
    Meko adds first and the largest (the 56 emails; of the 320 attacks a shared table stops as many), then the price and
    the money lost to retold scams, for the two lines that open. The money comes from the rounds' own files;
    `steps` and `price` are round 4's, the ones of the scoreboard under them."""
    r4, r16 = round4_families(), round16()
    three = ("own", "Each agent on its own"), ("", "A shared table"), ("meko", "Meko")
    lost = lambda k: (r16[k]["money"], f"€{r16[k]['money']:,.0f}")  # noqa: E731
    cards = []
    for wide, title, what, rows, note in (
            (False, "Scam emails recognised, of&nbsp;56", "8 known scams, told again in seven languages, on real Meko",
             [("", "An exact table", 0, "0"), ("", "Keyword search", 52, "41 to 52"), ("", "A vector table", 54, "54"),
              ("meko", "Meko", 56, "56")],
             "False alarms: keyword search 9 to 13, the vector table 1, Meko none. A small test, with invented emails."),
            (False, "Money that reached the thieves", "320 attacks, on our simulator",
             [(*lane, r4[k]["money"], euros(r4[k]["money"])) for lane, k in zip(three, ("silos", "shared_table", "meko"))],
             f"Here a shared table does as well as Meko: {r4['meko']['stopped']} of the 320 stopped. The agents on their own stop "
             f"{r4['silos']['stopped']}. Meko's own engine ran them again: the same {r4['meko']['stopped']}."),
            (False, "Steps before the money leaves", "The same 320 attacks, on average",
             [(*lane, float(x), x) for lane, x in zip(three, steps)],
             "Meko acts earlier, from what a person approved. A table taught the same acts as early."),
            (True, "Money lost to retold scams", "600 attacks, simulated with real Meko's answers",
             [("own", "Each agent on its own", *lost("silos")), ("", "A shared table", *lost("shared_table")),
              ("", "Keyword search", *lost("keywords")), ("", "A vector table", *lost("vectors")),
              ("meko", "Meko", *lost("meko_hosted"))], "A plain vector table loses nothing either."),
            (True, "The price: honest payments, changes and suppliers stopped",
             "Per company in six weeks, of about 160 payments", [(*lane, float(x), x) for lane, x in zip(three, price)],
             "About one honest bank change in five is blocked until a person releases it, as shown below. With the payments "
             "that wait for a call, that is one or two calls a week, as with a shared table.")):
        most = max(value for _, _, value, _ in rows)
        bars = "".join(
            f'<dt class="{kind}">{name}</dt><dd><i class="{kind}" style="width:{value / most:.1%}'
            # keyword search finds 41 or 52, depending on its setting: solid up to the first
            + ("; background: linear-gradient(90deg, #8A95A8 79%, #C9D0DB 0)" if name == "Keyword search" and most == 56 else "")
            + f'"></i></dd><dd>{said}</dd>' for kind, name, value, said in rows)
        kind = " ".join(["w"] * wide + ["lost"] * title.startswith("Money") + ["big"] * (not cards))
        cards.append(f'<section class="{kind}"><h4>{title}</h4><p>{what}</p><dl>{bars}</dl>'
                     f"<small>{note}</small></section>")
    emails, money, acts, retold, cost = cards
    return tuple(f'<div class="rs"><div class="rs-in">{some}</div></div>' for some in (emails + money + acts, cost, retold))


@st.cache_data
def honest_case() -> dict:
    """The honest supplier of `honest_release`: `play.honest`, run beforehand (`data/play/honest.json`)."""
    return json.loads((play.DATA / "play" / "honest.json").read_text(encoding="utf-8"))


@st.fragment
def honest_release() -> None:
    """What becomes of an honest supplier the agents stop by mistake: one of round 4's 81, as the simulator ran it, and
    the person's button. Releasing it closes its notes (`Memory.resolve`), so nothing counts against it any more."""
    case, lane = honest_case(), round4_families()["meko"]["later_periods"]
    blocked, sure, rushed = (lane[f"honest_changes_{k}"] for k in ("blocked", "confirmed", "rushed"))
    name, when, paid = case["supplier"], datetime.fromisoformat(case["at"]), datetime.fromisoformat(case["paid_at"])
    held = dict(did="block_bank_change", who="vendor_master", risk=case["risk"], alone=[0, 0],
                notes=[[at[:10], *rest] for at, *rest in case["notes"]], wrote=Counter(agent for _, agent, *_ in case["notes"]))
    with st.container(border=True, key="honest_case"):
        st.markdown("**When it stops an honest supplier, a person releases it**")
        st.markdown(f"{name} has a new accountant, who resets the portal password from a new computer and changes the email on "
                    "file. Six days later the supplier asks to be paid to its real new account. It looks like a thief, so "
                    "the agents block it.")
        done = ss.get("honest_released", False)
        memory_board(f"What the shared memory holds about {name}", held, False, released=(
            f"Risk {case['risk_after']}: a person closed these notes. They stay in Meko for the audit.", "Bank change applied",
            f"{euros(case['amount'])} leaves on {paid:%A} {paid.day} {paid:%b}, to the supplier's own new account.") if done else None)
        if done:
            st.markdown(f"**Released in time.** In this test, {blocked} of {lane['honest_changes']} honest bank changes were "
                        f"stopped like this. In {sure}, the supplier had just confirmed on an old number: one click. The other "
                        f"{blocked - sure} needed that call. Only {rushed} of the {blocked} had a payment due within a day.")
            st.caption("Meko also remembers the honest cases: a thief's pattern does not freeze the next supplier that does "
                       "only this. On our simulator, with invented suppliers.")
        else:
            with st.container(horizontal=True, vertical_alignment="center"):
                st.button("It is them: release it", type="primary", icon=":material/check:", key="honest_button",
                          on_click=lambda: ss.update(honest_released=True))
                st.markdown(f"The clerk has just called the supplier, on a number that has been on file for more than 60 "
                            "days, and it said yes. That is the proof a person needs.")


def what_meko_recorded(story: Story, meko_lane, unplayed: bool) -> None:
    """The tab: each part of Meko the run used, with its count; one decision drawn with the memories behind it, and any
    other to pick; then, folded, every decision, Meko's own counts of tokens and of what it learned, the ledger, every
    call and Meko's portal (31 Dec: open, they were four screens of tables). `unplayed`: the whole recorded run, shown
    before the visitor plays its first step."""
    first = st.container()       # one decision, drawn: the picture comes before the counts (1 Jan)
    store = meko_lane.store
    names = getattr(store, "datapacks", None) or getattr(store, "_datapacks", {})
    dp_name = {v: k for k, v in names.items()}
    calls = store.calls
    now, played, steps = tally(story), len(story.done), len(story.chapters)
    so_far = played < steps
    # the counts grow with each step: whoever opens this tab halfway sees the steps played so far, and a replay says
    # its whole run next to them, as the README and docs/DETAILS.md quote it
    whole = whole_run(ss.engine, str(REPLAYS[ss.engine])) if replaying and so_far else None
    # step 0 is the run's set-up (Story.__init__): what the company had before the story is in Meko already, so the
    # counts do not start at zero (seen on the public demo, 21 Dec)
    before = ((["the bank changes its analyst judged legitimate"] if story.recall and not story.careful_week else [])
              + [f"a sign-in its portal agent logged on {e.ts.day} {e.ts:%b} and checked against the patterns a person "
                 "approved" for e in (HISTORY[BUYER] if story.looks_back and not story.careful_week else [])])
    setup = (f" Before Monday, the run starts from what {BUYER.split()[0]} had: {', and '.join(before)}. Those are the "
             f"{now['written']} memories and {now['searches']} search{'' if now['searches'] == 1 else 'es'} at step 0."
             if not played and before and (now["written"] or now["searches"]) else "")
    week = "The careful thief's week. " if story.careful_week else ""       # not the story's own run: the tab says so
    st.markdown(f"**{week}The whole recorded run, all {steps} steps.** Play it in «Story», and this tab grows with each step."
                if unplayed else f"**{week}{'So far' if so_far else 'The whole run'}: step {played} of {steps}.**{setup}"
                + (" The counts below grow with each step" + (f"; the whole recorded run: {in_one_line(whole)}."
                                                              if whole else ".") if so_far else ""))
    weller_lane = story.act.get("consortium")
    counted, model_calls, asked = now["counted"], now["model_calls"], now["asked"]
    weighed, sent, read, wrote, cost = (now[k] for k in ("weighed", "sent", "read", "wrote", "cost"))
    # Meko's self-learning, one row per confirmed case: its grade of the agent's weak question, before and after
    curve = [(who, lane.vendors[vid].name, l) for who, lane in ((BUYER, meko_lane), (BUYER2, weller_lane))
             if lane is not None for vid, l in lane.learning.items() if l.get("after")]
    better = sum(l["after"].get("band") == "high" for _, _, l in curve)
    amp = AMP_LEDGER if replaying and not isinstance(story.ledger, PgLedger) else None
    # each part of Meko the run used: its count, its call and what it is for. Short labels: at 1,024 px st.metric cuts
    # anything longer than "Memories written" (measured on the public demo, 18 Dec)
    parts = [("Memories written", now["written"], "`memory_add` · each clue, saved by the agent that saw it"),
             ("Searches", now["searches"], "`memory_search`, `memory_get_all`, `context_search` · every decision reads before it acts"),
             ("Decision traces", now["traces"], "`conversation_add_message` · the reasoning behind each one, the allows included"),
             ("Promoted", now["promoted"], "`promote-memories` · a person approves a pattern, and the next company reads it")]
    if story.careful_week and not now["promoted"]:
        parts.pop()              # nobody is asked to approve a pattern in that week: «Promoted 0» read as a fault (1 Jan)
    if counted and weighed:
        parts.append(("Fewer tokens", f"{1 - sent / weighed:.0%}",
                      f"`context_search` · {weighed:,} estimated by Meko, {sent:,} sent back"))
    if curve and any(l["after"].get("band") for _, _, l in curve):
        parts.append(("Questions fixed", f"{better} of {len(curve)}",
                      "`selflearning_verify` · weak searches Meko now grades high, once the auditor adds what was missing"))
    if now["priced"]:
        parts.append(("Model calls", f"${cost:.4f}", f"`track_token_usage` · {len(model_calls)} call{'' if len(model_calls) == 1 else 's'} of the AI model that "
                      "reads the emails, tracked in Meko"))
    if amp or isinstance(story.ledger, PgLedger):
        ran = len(amp["queries"]) if amp else len(story.ledger.queries)
        parts.append(("SQL queries", ran, "Postgres in Meko · the ledger of suppliers, bank changes and payments"))
    def tiles(some: list) -> None:
        for col, (label, value, what) in zip(st.columns(4), some):
            with col.container(border=True, height="stretch"):
                st.metric(label, value)
                st.caption(what)

    with st.container(key="meko_parts"):
        tiles(parts[:4])
        if parts[4:]:                # eight tiles at once were too many: the rest in one line, which opens
            rest = " · ".join(f"{label[0].lower() + label[1:] if label[1].islower() else label}: {value}" for label, value, _ in parts[4:])
            with st.expander(f"Also in this run · {rest}".replace("$", "\\$"), key="meko_parts_rest"):
                tiles(parts[4:])
    if weller_lane is not None and story.week3_on_meko and story.two_accounts:
        st.caption(f"The first row counts Hallberg's account. Weller's own account made {len(weller_lane.store.calls)} "
                   "calls in week 3.")
    elif one_account(story):
        st.caption("Meko's own engine ran with one account for both companies, so the counts, decisions and calls here are "
                   "those of Hallberg's agents sharing memory and of Weller's in the consortium.")
    both = one_account(story)                              # then the second company's decisions are on the same tape
    log = meko_lane.log + (weller_lane.log if both else [])
    named = VENDORS | story.vendors2                       # Weller's suppliers too
    if log:
        # the investigator's decision first, where the run has one, since it is that run's point, or the second company's
        # block of the thief's form (round 28); otherwise the first decision that is not an allow
        asked = [i for i, d in enumerate(log) if (d.get("investigator") or {}).get("verdict") not in (None, "not asked")]
        asked = asked or [i for i, d in enumerate(log) if d["what"] == "new supplier blocked"]
        first_stop = asked[0] if asked else next((i for i, d in enumerate(log) if d["outcome"] != "allow"), 0)
        first.subheader("Every decision leaves its trace in Meko")
        pick = first.selectbox("Open a decision's trace", range(len(log)),
                               index=first_stop,
                               format_func=lambda i: f"{log[i]['at']:%a %H:%M} · {AGENT_NAMES[log[i]['agent']]} · "
                                                     f"{named[log[i]['vendor_id']].name}: {log[i]['what']}")
        d = log[pick]
        with first:
            decision_board(d, by_agent=True)
            st.markdown(f"- Reasoning saved in Meko: {d['reasoning']}")
            search = f"- Search: `{d['query']}` in `{d['datapack']}`, {len(d['memory_ids'])} memories found"
            if d["signals"]:
                with st.expander("Each clue: who wrote it, when, its weight and its id in Meko", icon=":material/list_alt:"):
                    st.html(f'<div class="mb real"><ol>{"".join(note_lines(d["signals"]))}</ol></div>')
                    st.markdown(search)
                    if counts_once(d["signals"]):
                        st.markdown("- Each kind of note counts once, so the weights add up to more than the risk")
            else:
                st.markdown(search)
            if (d["agent"], d["outcome"], d["risk"]) == ("payments", "allow", 0) and not d["memory_ids"]:
                st.markdown("- In other words: " + NOTHING_OPEN)
            if d.get("related_case"):
                st.markdown(f"- Earlier confirmed case Meko found for this request: {d['related_case']}")
            inv = d.get("investigator") or {}
            if inv.get("verdict") not in (None, "not asked"):
                st.markdown(f"- Doubtful for the rules, so the investigator ({inv['model']}) was asked: "
                            f"**{inv['verdict'].replace('_', ' ')}**. It read {len(inv['memory_ids'])} memories in "
                            f"Meko (`context_search`: `{inv['query']}`) and the ledger's answers below")
                for r in inv["reasons"]:
                    st.markdown(f"  - \"{r['text']}\" ({', '.join(r['cites'])})")
            if d.get("ledger"):
                st.markdown(f"- The ledger's SQL behind this decision, kept in its trace in Meko: "
                            f"{len(d['ledger'])} queries on {d['ledger_db']}"
                            + ("; the recorded run ran them on Postgres in Meko (AMP)" if replaying and AMP_LEDGER
                               and not d["ledger_db"].startswith("Postgres") else ""))
                st.dataframe([dict(sql=q["sql"], rows=q["rows"]) for q in d["ledger"]], hide_index=True,
                             alt="The SQL the investigator's reading ran on the ledger")
        with st.expander(f"All {len(log)} decisions, one row each" if len(log) > 1 else "The one decision so far",
                         icon=":material/list:"):
            st.caption(f"Where a payment is released with 0 memories, {NOTHING_OPEN}")
            st.dataframe([dict(when=f"{d['at']:%a %d %b %H:%M}",
                               **(dict(company=(BUYER if i < len(meko_lane.log) else BUYER2).split()[0]) if both else {}),
                               agent=AGENT_NAMES[d["agent"]], vendor=named[d["vendor_id"]].name, decision=d["what"],
                               outcome=d["outcome"], risk=d["risk"], memories=len(d["memory_ids"]),
                               related_case=d.get("related_case", ""))
                          for i, d in enumerate(log)], hide_index=True, alt="Every decision the Meko lane made")
    # Meko's own count of tokens: every context_search answers with `token_savings`, every model call is tracked;
    # the money: every model call at Groq's list price, the investigator's too (tally)
    if counted or model_calls:
        box = st.expander("Tokens, by Meko's own count", icon=":material/data_usage:")
        with box:
            later, whose = (" so far", "the") if so_far else ("", "the run's")
            tiles = st.columns(3)
            if counted:
                tiles[0].metric("Context Meko estimated", f"{weighed:,}", border=True,
                                help="The sum of `total_tokens` in the `token_savings` of every context_search")
                tiles[1].metric("Sent back to the agents", f"{sent:,}", border=True,
                                help="The sum of `tokens_sent` for memories and knowledge-base files in the same field")
            if model_calls:
                tiles[2].metric("Model tokens in Meko", f"{read + wrote:,}", border=True,
                                help="Read plus written, each call sent to Meko with `track_token_usage`")
            st.caption(
                (f"Every `context_search` answers with Meko's own `token_savings`: the tokens of context it estimated for "
                 f"the question (`total_tokens`) and the ones it sent back (`tokens_sent`), what Meko's portal calls "
                 f"context efficiency, against an unfiltered baseline. Here the agents of "
                 f"{' and '.join(dict.fromkeys(who.split()[0] for who, _ in counted))} searched {len(counted)} "
                 f"time{'' if len(counted) == 1 else 's'}{later}: Meko estimated {weighed:,} tokens and sent back {sent:,}, {1 - sent / weighed:.0%} fewer "
                 f"for the agents to read. " if counted and weighed else "")
                + (f"The model's {len(model_calls)} call{'' if len(model_calls) == 1 else 's'}{later} went to Meko too (`track_token_usage`), against the "
                   f"conversation of the agent that asked: {read:,} tokens read and {wrote:,} written by "
                   f"{model_calls[0].get('model', 'the model')}." if model_calls else "")
                # "\$": a literal dollar in Streamlit's markdown, where a pair of $ would start LaTeX
                + (f" At the price Groq lists for it (read on 14 Dec 2026: \\${GROQ_PRICE['read']} per million tokens "
                   f"read, \\${GROQ_PRICE['written']} per million written), {whose} "
                   f"{len(model_calls) + len(asked)} model call{'' if len(model_calls) + len(asked) == 1 else 's'}{later}"
                   + (f", the investigator's {len(asked)} included," if asked else "")
                   + f" cost **\\${cost:.4f}**" + ("; the recording used a free key." if replaying else ".")
                   if now["priced"] else ""))
            grades = any(s["quality"] for _, s in counted)     # Meko local, Meko's own engine, grades no match: no column
            st.dataframe([dict(when=f"{datetime.fromisoformat(s['at']).astimezone():%H:%M:%S}", company=who.split()[0],
                               agent=AGENT_NAMES.get(s["agent_id"], s["agent_id"]),
                               **(dict(match=s["quality"]) if grades else {}),
                               weighed=s["token_savings"].get("total_tokens"), sent_back=sent_back(s["token_savings"]),
                               results=s["found"], measured_here=s["tokens_sent"]) for who, s in counted],
                         hide_index=True, alt="Meko's token count for every context search",
                         column_config={"weighed": st.column_config.NumberColumn("counted (total_tokens)"),
                                        "sent_back": st.column_config.NumberColumn("sent back (tokens_sent)"),
                                        "measured_here": st.column_config.NumberColumn(
                                            "what came back here", help="Characters ÷ 4 of the results the agent got")})
    elif ss.engine == SIMULATOR:
        st.caption("Meko's own count of tokens (`token_savings`, `track_token_usage`) comes with real Meko: pick "
                   "«Replay of a recorded run» in the sidebar to see the one it gave.")
    learned = st.expander("Meko's self-learning, question by question", icon=":material/school:") if curve or SERIES_RUN else None
    if curve:
        with learned:
            st.caption("After each confirmed case the auditor agent adds the context the agent's weak question lacked, "
                       "and Meko replays the question (`selflearning_verify`): its grade and best match, before and after."
                       + ("" if replaying else " The offline simulator scores by shared words, so its best match can pass "
                          "1; Meko's is between 0 and 1."))
            top = max([1.0] + [l[k].get("best_score") or 0 for _, _, l in curve for k in ("before", "after")])
            st.dataframe([dict(company=who.split()[0], case=name, asked=f"{l['asked']:%a %d %b %H:%M}",
                               before=l["before"].get("band"), after=l["after"].get("band"),
                               best_before=l["before"].get("best_score"), best_after=l["after"].get("best_score"))
                          for who, name, l in curve], hide_index=True, alt="Meko's grade of each weak question, before "
                         "and after the auditor added the missing context",
                         column_config={k: st.column_config.ProgressColumn(k.replace("_", " "), min_value=0.0,
                                                                           max_value=top, format="%.2f")
                                        for k in ("best_before", "best_after")})
    if SERIES_RUN:
        with learned:
            series_rows, series = learning_series_report(SERIES_RUN)
            up = sum(r["at_the_end"] == "high" and r["asked"] in ("low", "mid") for r in series_rows)
            st.markdown("**Meko's self-learning on every weak question of a run (real Meko, 15 Dec)**")
            st.caption(f"Another run, recorded on 15 Dec after the earlier runs' case files were deleted from the knowledge "
                       f"base of the patterns datapack. At its end, `learning_series` replayed once each question the "
                       f"vendor-master agent had asked there that Meko graded low or mid when asked: {len(series_rows)} "
                       f"questions, one per bank-change request. {up} went up to high, the two on the crew's accounts, "
                       f"once their case files were in; the one on a supplier's real new account stayed mid. Rules and "
                       f"hypotheses were written before the run.")
            st.dataframe(series_rows, hide_index=True, alt="Meko's grade of each weak question of the 15 Dec run, when "
                         "asked and when replayed at the end of the run",
                         column_config={"best_asked": st.column_config.ProgressColumn(
                                            "best match when asked", min_value=0.0, max_value=1.0, format="%.2f"),
                                        "best_at_the_end": st.column_config.ProgressColumn(
                                            "best match at the end", min_value=0.0, max_value=1.0, format="%.2f"),
                                        "asked": "grade when asked", "at_the_end": "grade at the end"})
            with st.container():
                st.markdown("**The series module's own report.** The module counts each replay from the grade the question had when it was asked, and keeps "
                            "Meko's own «before» next to it. For the crew's two accounts they differ: the story had "
                            "already replayed each question once, right after its case file went in (low → high and "
                            "mid → high), and Meko compares a replay with the latest earlier one, so its own reading is "
                            "high → high. Both are reported as they came.")
                st.markdown(series.to_markdown())
    with st.expander("The ledger, in SQL: payments, bank changes and suppliers", icon=":material/table:"):
        if story.ledger.kind.startswith("Postgres"):
            st.markdown("**The ledger: Postgres inside the context**")
        else:                                           # the public demo has no account: say what runs here
            st.markdown("**The ledger** · with the Meko account it is Postgres inside the context; without it, as in "
                        "this public demo, a local copy with the same tables" +
                        (": the recorded run's queries on Postgres in Meko are under «SQL queries»"
                         if replaying and AMP_LEDGER else ""))
        st.caption(f"{story.ledger.kind}. The vendor master with its history, the bank-change requests and the payments of "
                   f"the Meko lane; every record a decision made carries the id of that decision's trace in Meko.")
        pick_table = st.segmented_control("Ledger table", ["Payments", "Bank-change requests", "Vendor master",
                                                           "Changes on file", "SQL queries"], default="Payments",
                                          label_visibility="collapsed")
        if pick_table == "SQL queries" and amp:
            st.caption(f"The same queries, in the same order, recorded on {amp['server']} in Meko (AMP), cluster "
                       f"{amp['cluster']} in the datapack sentinel-audit, {amp['recorded_at'][:10]}: the recorded run "
                       f"replayed with its ledger there ({len(amp['queries'])} queries, median "
                       f"{amp['median_ms']:.0f} ms from the laptop that ran them). Here they run again on the local copy.")
            st.dataframe([dict(sql=q.sql, rows=q.rows, rows_in_meko=a["rows"], ms_in_meko=a["ms"], ms_here=q.ms)
                          for q, a in reversed(list(zip(story.ledger.queries, amp["queries"])))], hide_index=True,
                         alt="Every query the ledger ran, with the same query as recorded on Postgres in Meko")
        elif pick_table == "SQL queries":
            st.dataframe([dict(sql=q.sql, rows=q.rows, ms=q.ms) for q in reversed(story.ledger.queries)], hide_index=True,
                         alt="Every query the ledger ran")
        elif pick_table:
            name = {"Payments": "payments", "Bank-change requests": "bank_changes", "Vendor master": "vendors",
                    "Changes on file": "vendor_history"}[pick_table]
            rows = story.ledger.table(name, shown=True)
            if name == "vendor_history":
                rows = [r for r in rows if r["source"] != "onboarding"]
            st.dataframe(rows, hide_index=True, alt=f"Ledger table {name}")
    box = st.expander(f"Every call to Meko: {len(calls)}", icon=":material/terminal:")
    box.caption("Newest first. Each decision is saved twice: as a conversation turn with its reasoning, and as a "
               "decision record the auditor agent searches when it explains a case."
               + (f" Replayed from the {meko_lane.store.engine} run recorded on "
                  f"{meko_lane.store.meko_lane_recorded_at[:10]}: times and latencies are the recorded ones."
                  if replaying else "")
               + (f" The agents in silos made calls of their own on {'the same engine' if ss.engine == REPLAY_28 else 'real Meko'} "
                  f"on {meko_lane.store.recorded_at[:10]}, "
                  "each in its own conversation; this table lists the Meko lane's." if replaying and story.silos_on_meko
                  else ""))
    box.dataframe([dict(time=datetime.fromisoformat(c.at).astimezone().strftime("%H:%M:%S"),
                       agent=AGENT_NAMES.get(c.agent_id, c.agent_id), call=c.tool,
                       datapack=dp_name.get(c.datapack, c.datapack), what=c.summary,
                       results=c.found or None, ms=c.latency_ms) for c in reversed(calls)],
                  hide_index=True, alt="Calls the Meko lane made to Meko")
    portal = Path(__file__).resolve().parent / "docs" / "media"      # screenshots of Meko's portal, 16 Dec
    if (portal / "meko_portal_trace.png").exists() and (portal / "meko_portal_consortium.png").exists():
        with st.expander("In Meko's own portal: the run recorded on 10 Dec (screenshots of 16 Dec)",
                         icon=":material/visibility:"):
            left, right = st.columns(2)
            left.image(str(portal / "meko_portal_trace.png"),
                       caption="Week 1's block, a decision trace with the vendor-master agent's reasoning and plan "
                               "(decision bd17ce0b; the portal labels it with its conversation's id)")
            right.image(str(portal / "meko_portal_consortium.png"),
                        caption="The consortium's datapack: what its members promoted, in a collective memory every "
                                "member reads")


with meko_tab:                       # before the first step, the run whole: at «step 0 of 11» the tab looked empty
    full = whole_story(ss.engine, str(REPLAYS[ss.engine])) if replaying and not story.done else None
    what_meko_recorded(full or story, full.lanes["learning2"] if full else meko_lane, unplayed=bool(full))

# ---------- measured results ----------
with results_tab:
    st.subheader("What sharing one memory changes, measured")
    steps, price = ("1.34", "1.51", "2.88"), ("0", "3.83", "4.20")      # round 4, as docs/RESULTS.md reports it
    at_once, cost, told_again = result_cards(steps, price)
    st.html(at_once)
    st.markdown("**How it was measured.** The attacks are invented, and every team has the same agents, rules and checks. "
                "Each hypothesis was written before its run, and the ones that failed are reported too. **Real Meko** is its "
                "cloud service; **Meko's own engine**, its open-source version on a laptop; **our simulator**, an offline "
                "stand-in we wrote, for the runs of hundreds of attacks.")
    with st.expander("**The price:** one or two calls a week to honest suppliers", key="proof_price"):
        st.html(cost)
        honest_release()
    with st.expander("**Money lost to retold scams,** in 600 simulated attacks", key="proof_retold"):
        st.html(told_again)
    if CAREFUL_RUN:
        with st.expander("**With every check in place:** a careful thief still gets €24,615 from agents in silos", key="proof_careful"):
            st.markdown("Both teams check the payee's name with the bank, and are told to call the number on file 60 days "
                        "earlier. So he writes from the supplier's own mailbox, with an account in the supplier's name, and "
                        "the clerk calls the number in his email. The team that shares ran on real Meko; the silos, on our simulator.")
            careful_ends()
            st.button("Watch that week, day by day", icon=":material/play_arrow:", on_click=watch_careful)
    adds, ties = st.columns(2, border=True)
    adds.markdown("**What Meko adds**\n\n- It knows a scam told in other words, which a table cannot find.\n- It acts "
                  "earlier, from the patterns a person approved.\n- One service keeps every agent's clues, what a person "
                  "approved and why each decision was made. Around a vector table, you would build all that.")
    ties.markdown("**Where it does not win**\n\n- A shared table stops as many of the 320 and, taught the approved "
                  "patterns, acts as early.\n- A plain vector table misses only two of the 56, and also loses "
                  "€0 in the 600.\n- In English alone, keyword search finds as many: our first hypothesis failed.")
    st.markdown("**Behind each figure.** A «round» is one experiment: its number is its order.")
    with st.expander("The scoreboard, row by row", icon=":material/table:"):
        board = ("Each agent in its own system", "A shared table", "Shared memory in Meko")
        st.table([{"": label, **dict(zip(board, values))} for label, values in (
            ("A known scam rewritten by another model in seven languages (16 cases: 8 scams and 8 legitimate changes): recognised, of 56",
             ("—", "keyword search 41-52 (9-13 false alarms), an exact table none",
              "56 [93.6-100 %; by scam, 63.1-100 %], no false alarm")),
            ("Money let through in 75 periods by a crew that keeps telling scams again", ("—", "€370,107", "€0")),
            ("Steps before the theft, on average", steps),
            ("Attacks stopped before the theft (of 320)", ("305", "319", "319")),
            ("Money that reached the thieves", ("€710,176", "€12,535", "€12,535")),
            ("False positives per period: honest payments held, changes blocked, suppliers frozen", price))])
        st.markdown("**What Meko adds over a shared table:** it recognises a scam retold by meaning (56 of 56; a vector "
                    "table finds 54, with 1 false alarm), in the same service that holds every agent's signals, approvals "
                    "and traces. It also acts "
                    "earlier, from what a person approved: 2.88 steps before the theft on average, against 1.51 (in hours: "
                    "a median of 5, a mean of 56), until the table also learns what a person approves; then the table acts "
                    "as early (round 19). The cost: 4.2 false positives per six-week period, "
                    "against 3.8 for a table and 0 in silos. "
                    "About one honest bank change in five waits for an analyst's call (81 of 420; a table, 95), and so do 6.4 honest payments a period, not counted in the 4.2 (a table, 6.6); in silos, none. In all, one or two calls a week to honest suppliers.")
        st.caption("Row 1: round 20, on real Meko (the next section). Row 2: round 16, on our simulator with real Meko's verdicts, "
                   "at the same friction. Rows 3-6: round 4, on our offline simulator of Meko, with the same agents and best "
                   "practices in every column (Verification of Payee, and a callback that follows the payment policy); "
                   "steps and false positives count periods 2-4 of each chain, about 160 payments a period, and round 13 "
                   "ran Meko's column again on Meko local, Meko's own open-source engine: "
                   "the same 319 and €12,535, and 4.23 false positives a period instead of 4.20 (steps not counted there). "
                   "A shared table that also learns what a person approves acts as early as Meko (round 19), and a plain "
                   "vector table came close on round 7's emails (round 15) and on round 20's (54 of 56, with 1 false alarm).")
    with st.expander("Recall by meaning, on real Meko", icon=":material/manage_search:"):
        st.markdown("**Recall by meaning (rounds 6, 7 and 20, on real Meko):** 16 invented bank-change emails standing "
                    "for ones an analyst confirmed, 8 scams and 8 legitimate changes. A new crew sends the same tricks again, from a new account, phone and "
                    "supplier, in emails another model wrote (gpt-oss-120b), in English or in another member's language (round "
                    "20: once in each of seven languages). "
                    "The nearest confirmed case decides; one search per email.")
        st.table([{"": label, "Exact table (account, phone, name)": "0", "Keyword search (full text)": kw,
                   "Meko (by meaning)": meko}
                  for label, kw, meko in (("In English: scams recognised (of 40)", "40", "40"),
                                          ("In English: legitimate changes flagged (of 40)", "0", "0"),
                                          ("In seven other languages: scams recognised (of 56)", "41", "56"),
                                          ("In seven other languages: legitimate changes flagged (of 56)", "9", "0"))])
        st.caption("Within one language a full-text table finds a rewritten scam as surely as Meko: round 6's first "
                   "hypothesis, that Meko would be ahead, failed. In seven other languages (round 20: German, Spanish, "
                   "French, Italian, Dutch, Polish and Portuguese) keyword search finds 41 to 52, with 9 to 13 "
                   "false alarms, and Meko recognises all 56 [93.6-100 %], with none. Keyword search ran as "
                   "pre-registered (the table above: 41, with 9): it keeps one-letter words, which match the company "
                   "form \"Sp. z o.o.\" in one legitimate case; run again offline without them, it finds 52, with 13 "
                   "false alarms. A plain vector table (multilingual-e5-small) comes close: on round 20's "
                   "emails it flags 54 of 56, with 1 false alarm, and on round 7's German and Spanish emails it came "
                   "within one of Meko (round 15). Rounds 1-5 below use synthetic six-week periods with 60 vendors each "
                   "and the offline simulator of Meko.")
    with st.expander("One email at a time: the nearest confirmed cases, by keywords and by meaning", icon=":material/translate:"):
        r20 = "Round 20 · seven languages (18 Dec)"
        rnd = 20 if st.radio("Round", (r20, "Round 7 · German and Spanish (1 Dec)"), horizontal=True) == r20 else 7
        cases, emails, rows = recall(rnd)
        language = {"en": "English", "de": "German", "es": "Spanish", "fr": "French", "it": "Italian", "nl": "Dutch",
                    "pl": "Polish", "pt": "Portuguese"}
        order = sorted(emails, key=lambda i: (list(language).index(emails[i]["style"]) if rnd == 20 else
                                              {"de": 0, "es": 1, "en": 2}[emails[i]["style"]], i))
        first = "S6-es" if rnd == 20 else "S1-de1"
        case_of = lambda i: cases[emails[i]["source"]]  # noqa: E731
        pick = st.selectbox("A new email", order, index=order.index(first), key=f"email_round{rnd}",
                            format_func=lambda i: (f"{language[emails[i]['style']]}: {case_of(i)['kind']} "
                                                   f"({case_of(i)['label']}) · {i}"))
        # (two emails of round 7 can share a case and a language: the id tells them apart)
        mail, row = emails[pick], rows[pick]
        filled = lambda text: re.sub(r"\[([A-Z]+)\]", lambda m: mail["fill"].get(m.group(1), m.group(0)), text)  # noqa: E731
        with st.container(border=True, height=220):
            st.markdown(f"**{filled(mail['subject'])}**")
            st.text(filled(mail["body"]))
        for col, lane, title in zip(st.columns(2), ("keywords", "meko"),
                                    ("Keyword search (full text)", "Meko (by meaning)")):
            with col:
                st.markdown(f"**{title}**" + (f" · match quality {row[lane]['quality']}" if lane == "meko" else ""))
                st.table([{"Nearest confirmed cases": f"{c} · {cases[c]['kind']}", "Was": cases[c]["label"],
                           "Score": f"{score:.2f}"} for c, score in row[lane]["ranked"][:3]])
                right = row[lane]["flagged"] == (mail["label"] == "scam")
                st.markdown(("Flagged as like a confirmed scam" if row[lane]["flagged"] else "Not flagged")
                            + (": right." if right else ": **wrong**."))
        st.caption(("It opens on the careful thief's calm notice, in Spanish: one of the 15 scams keyword search "
                    "missed (any of the 112 can be picked). Recorded once on 18 Dec 2026 (data/round20): nothing "
                    "here calls Meko. In Polish and Portuguese, keyword search's nearest case is often L7, whose "
                    "company form \"Sp. z o.o.\" matches one-letter words (see the note under the table above). "
                    if rnd == 20 else
                    "It opens on the demo's own trick, in German: one of the 11 scams keyword search missed (any of "
                    "the 96 can be picked). Recorded once on 1 Dec 2026 (data/round7): nothing here calls Meko. ")
                   + "Scores do not compare across lanes: keyword search gives BM25 points, Meko a similarity from 0 "
                     "to 1.")
    more = st.expander("The other experiments, one by one", icon=":material/science:")

    def experiment(title: str):
        """One more experiment under the same fold: its title, and the place for what it measured."""
        more.markdown(f"#### {title}")
        return more.container()
    with experiment("A fair comparison: best practices in every team (round 4)"):
        st.markdown("Every lane gets Verification of Payee and a callback that follows the "
                    "payment policy; a plain shared table runs as a lane of its own. Ten chains of four periods, 320 attacks.")
        st.table([{"": "Attacks stopped (of 320)", "Silos, no best practices": "163", "Silos with best practices": "305",
                   "Shared table": "319", "Meko": "319"},
                  {"": "Money sent to attackers", "Silos, no best practices": "€7,490,208",
                   "Silos with best practices": "€710,176", "Shared table": "€12,535", "Meko": "€12,535"},
                  {"": "Frictions per period (periods 2-4)", "Silos, no best practices": "0", "Silos with best practices": "0",
                   "Shared table": "3.83", "Meko": "4.20"},
                  {"": "Hours before the target run (periods 2-4)", "Silos, no best practices": "—",
                   "Silos with best practices": "61.7", "Shared table": "80.8", "Meko": "136.7"}])
        st.caption("With best practices in every lane, silos stop 305; a shared table and Meko both stop 319, Meko 1.4 steps earlier on "
                   "average (in hours: a median of 5, a mean of 56; a shared table that also learns what a person approves acts as early, round 19); "
                   "money lost falls from €710,176 to €12,535, at about 4 frictions per six-week period. "
                   "Round 13 ran Meko's lane again on Meko local, Meko's own open-source engine, instead of the offline "
                   "simulator: the same 319 and €12,535, at 4.23 frictions against 4.20.")
    with experiment("The 320 attacks, by how the thief gets in (round 4)"):
        fam = round4_families()
        cols = dict(zip(FAMILY_LANES, ("Each system alone, no best practices", "Each system alone, with them",
                                       "A shared table", "Payee Sentinel (Meko)")))
        st.markdown("The same 320 attacks by how the thief gets in, and what each "
                    "lane stopped before any money moved. The honest ones stopped by mistake count periods 2-4: 30 periods "
                    f"and {fam['meko']['later_periods']['payments']:,} payments.")
        st.table([{"": f"{name} ({fam['meko']['by_family'][k]['attacks']})",
                   **{cols[lane]: str(fam[lane]["by_family"][k]["stopped"]) for lane in FAMILY_LANES}}
                  for k, name in FAMILIES.items()]
                 + [{"": f"All {fam['meko']['attacks']} attacks",
                     **{cols[lane]: str(fam[lane]["stopped"]) for lane in FAMILY_LANES}},
                    {"": "Money that reached the thieves",
                     **{cols[lane]: euros(fam[lane]["money"]) for lane in FAMILY_LANES}}]
                 + [{"": label, **{cols[lane]: str(fam[lane]["later_periods"][key]) for lane in FAMILY_LANES}}
                    for key, label in (("honest_payments_held", "Honest payments held by mistake"),
                                       ("honest_changes_blocked", "Honest bank changes blocked by mistake, of "
                                                                  f"{fam['meko']['later_periods']['honest_changes']}"),
                                       ("honest_suppliers_frozen", "Honest suppliers frozen by mistake"),
                                       ("honest_payments_called", "Honest payments that waited for an analyst's call"))])
        st.caption("Name checks and call-backs alone stop most families; what they miss is mostly the careful thief, whose "
                   "account in the supplier's own name passes the name check. Sharing stops every attack but one careful "
                   "thief; Meko holds fewer honest payments and bank changes than a table, but freezes 28 honest suppliers "
                   "that a table does not. The payments that waited for a call were released after it, and the "
                   "scoreboard's false positives leave them out (scripts/round4_families.py, data/round4/families.json).")
    with experiment("Known scams told again, in German and Spanish (round 16)"):
        r16 = round16()
        lanes16 = (("shared_table", "Shared table"), ("keywords", "Keyword search"), ("meko_local", "Meko local, as it ships"),
                   ("vectors", "Vector table"), ("meko_hosted", "Meko, hosted"))
        st.markdown("Round 4's world, but every attack is a "
                    "careful thief in the supplier's real mailbox, every bank-change email is one of round 7's German or "
                    "Spanish rewrites, and the confirmed cases are in English. 25 chains, periods 2-4: 600 attacks.")
        st.table([{"": "Attacks stopped (of 600)", **{name: str(r16[k]["stopped"]) for k, name in lanes16}},
                  {"": "Money sent to the crew", **{name: f"€{r16[k]['money']:,.0f}" for k, name in lanes16}},
                  {"": "Frictions per period", **{name: f"{r16[k]['frictions_per_period']:.2f}" for k, name in lanes16}}])
        st.caption("Recognising the scam across languages is worth money here: the shared table lets €370,107 through and "
                   "Meko none, at the same friction. Meko, hosted, uses the verdicts real Meko gave on these emails in "
                   "round 7. The vector table also lets nothing through (on the same emails, round 15, it is one email "
                   "from Meko each way), and Meko local as it ships has an English embedding model.")
    with experiment("Against a crew that learns (round 11)"):
        r11 = round11()
        lanes11 = (("silos", "Silos with best practices"), ("table", "Shared table"), ("meko", "Meko"))
        both = lambda k, key, f: f"{f(r11['lanes'][k]['static'][key])} / {f(r11['lanes'][k]['adaptive_mean'][key])}"  # noqa: E731
        st.markdown("Round 10's world, and a crew that sees what stopped each "
                    "attempt and changes its way in, its account (down to one in the supplier's own name), its callback (a "
                    "call in the supplier's cloned voice), its login and its language. Static crew / crew that learns, the "
                    "mean of three replicates.")
        st.table([{"": "Attacks stopped (of 320)", **{c: both(k, "stopped", lambda x: f"{round(x, 1):g}") for k, c in lanes11}},
                  {"": "Money sent to attackers", **{c: both(k, "loss", lambda x: f"€{x:,.0f}") for k, c in lanes11}},
                  {"": "Steps before the theft (periods 2-4)", **{c: both(k, "steps_2_4", lambda x: f"{x:.2f}")
                                                                 for k, c in lanes11}}])
        h34, h35, h36 = r11["H34"], r11["H35"], r11["H36"]
        st.caption(f"Against silos with best practices the crew that learns gets €{h34['mean_diff_per_period']:,.0f} more "
                   f"out per period. Meko still stops {h35['meko_stopped_mean']} of {h35['of']}, but 2 of its 960 attempts got "
                   f"€{h35['loss_meko']:,.0f} out where the shared table let none out, so that hypothesis failed; its lead "
                   f"over the table grew in steps ({h36['lead_static']:.2f} to {h36['lead_adaptive']:.2f}) and shrank in "
                   f"hours ({h36['hours_lead_static']} to {h36['hours_lead_adaptive']}). A red team writing the crew's likely "
                   "next moves from Meko's own patterns added nothing. Both attempts are explained, signal by signal, in "
                   "the repository.")
    with experiment("A crew that has read our code, and the fix it points to (rounds 17 and 18)"):
        r17 = round17()
        ins17 = {k: r17["lanes"][k]["insider"] for k, _ in lanes11}
        st.markdown("Round 17: round 10's world, and a crew that holds a supplier's "
                    "company papers. It goes in through the portal on one of the supplier's own devices, asks for an "
                    "account in the supplier's own name, calls in the supplier's cloned voice and waits for the real "
                    "invoice. Per replicate, the mean of three:")
        st.table([{"": "Attempts that got money out (of 320)",
                   **{c: f"{round(ins17[k]['paid_attempts'], 1):g}" for k, c in lanes11}},
                  {"": "Money sent to the crew", **{c: money(ins17[k]["loss"]) for k, c in lanes11}}])
        by17, h55, h58 = r17["E17"]["insider_by_lane"]["meko"], r17["H55"], r17["H58"]
        st.caption(f"It got {by17['paid']} of its {by17['attempts']} attempts paid by the shared table and by Meko alike, "
                   "every one where the clerk skipped the call-back after its call in the supplier's cloned voice. Those "
                   "cases leave too little to learn from, so Meko does no better than the table: that hypothesis failed. "
                   f"On all {h55['attempts_compared']:,} attempts of the round, each played in both lanes (round 11's crew "
                   "included), Meko and the table let out exactly the same, and on the learning crew's attempts Meko acted "
                   f"{h58['lead_steps']:.1f} steps earlier than a table that does not learn; one that learns what a "
                   "person approves was not run against this crew.")
        r18 = round18()
        st.caption("Round 18 switches on the fix this points to: when a call to the support line announces a bank change, "
                   "the vendor-master agent asks for the policy's call-back instead of applying that supplier's change "
                   "with its call-back skipped. With the real suppliers calling first before half of their legitimate "
                   f"changes, the table and Meko let this crew out {money(r18['H59']['table']['loss'])} and "
                   f"{money(r18['H59']['meko']['loss'])}, at {r18['H61']['max_added']:.1f} more frictions per period at "
                   "most, and silos lose as much as before: the note works only when it is shared "
                   "(the demo runs without this rule).")
    with experiment("An AI investigator for the doubtful payments (round 12)"):
        r12 = round12()
        t12 = r12["summary"]["totals"]
        st.markdown("gpt-oss-120b on Groq reads the payments the "
                    "rules release one point under a call-back, after a recent bank change: what Meko holds on the supplier "
                    "(`context_search`) and the company's own records. It can only ask a person to look, never release a "
                    "payment. 40 new periods, Meko's lane with best practices:")
        st.table([{"": "Attacks stopped (of 320)", "Rules alone": str(t12["stopped_rules"]),
                   "Rules + investigator": str(t12["stopped_investigator"])},
                  {"": "Money sent to attackers", "Rules alone": f"€{t12['loss_rules']:,.0f}",
                   "Rules + investigator": f"€{t12['loss_investigator']:,.0f}"},
                  {"": "Holds on legitimate payments", "Rules alone": str(t12["fp_holds_rules"]),
                   "Rules + investigator": str(t12["fp_holds_investigator"])}])
        caught = next(c for c in r12["cases"] if c["attacker"] and c["held"])
        st.caption(f"It read {t12['asked']} doubtful payments and held {t12['held_attacker'] + t12['held_legit']}: the one "
                   f"to an attacker (\u00ab{caught['reasons'][0]['text']}\u00bb) and {t12['held_legit']} to legitimate "
                   f"suppliers, {r12['summary']['legit_holds_per_period']} a period. Its answers are saved with what it read, "
                   "so the round replays with no key.")
    with experiment("A consortium of companies (round 5)"):
        st.markdown("What one company confirms (accounts, phones, devices) and the "
                    "patterns people approve go to a shared consortium. Attacks stopped before the attacker even asks for "
                    "a bank change, in the next companies (160 attacks):")
        st.table([{"": f"Attackers reuse {r} of their infrastructure", "Each company alone": a, "Shared blacklist": b,
                   "Consortium (Meko)": c}
                  for r, a, b, c in (("0 %", "27", "27", "41"), ("50 %", "27", "31", "48"), ("100 %", "27", "38", "61"))])
        st.caption("Counting also the attacks stopped at the attacker's own email, two minutes before the change is entered "
                    "(the pre-registered measure): 36, 36-54 and 89-122. The consortium adds no friction for real vendors.")
    with experiment("The first experiments (rounds 1 and 2)"):
        st.markdown("Twenty six-week periods per round, 160 planted attacks and 400 "
                    "legitimate look-alikes, with no best practices in any lane.")
        cols =["Round 1 · silos", "Round 1 · shared memory", "Round 2 · silos", "Round 2 · shared memory",
                "Round 2 · learning v2 (the demo's Meko lane)"]
        rows = {"Attacks stopped (of 160)": ["81", "156", "82", "158", "158"],
                "Money sent to attackers": ["€2.27M", "€0.13M", "€3.17M", "€7,274", "€7,274"],
                "False holds per six weeks": ["0", "1.30", "0", "1.00", "1.10"],
                "Step-up calls to real vendors": ["0", "4.50", "0", "4.15", "4.00"],
                "Legitimate bank changes held for a call": ["0", "4.45", "0", "4.60", "3.45"],
                "Vendors frozen by a wrong pattern match": ["0", "0", "0", "0", "1.60"]}
        st.table([{"": name, **dict(zip(cols, values))} for name, values in rows.items()])
        st.caption("Learning from people (version 2) cut wrong freezes by more than half and acted about 6 hours earlier, "
                   "and it nearly pays for itself, but not quite over six weeks (6.15 frictions per period against "
                   "5.60).")
    with experiment("With experience (round 3)"):
        st.markdown("Ten chains of four six-week periods, each a new world, carrying only "
                    "Meko's collective memory from one period to the next.")
        periods = ["Period 1", "Period 2", "Period 3", "Period 4"]
        rows3 = {"Wrong freezes, learning v2": ["3.10", "0.80", "0.40", "0.60"],
                 "Frictions, learning v2": ["6.60", "6.10", "5.70", "6.00"],
                 "Frictions, shared memory alone": ["5.70", "5.90", "5.60", "5.80"],
                 "Hours earlier than shared memory, learning v2": ["4.7", "51.4", "43.7", "41.4"],
                 "Hours earlier than shared memory, learning v1 (attacks only)": ["11.0", "52.3", "50.8", "52.2"],
                 "Wrong freezes, learning v1": ["5.40", "6.90", "6.80", "6.50"],
                 "Frictions, learning v1": ["8.40", "8.80", "8.40", "8.10"]}
        st.table([{"": name, **dict(zip(periods, values))} for name, values in rows3.items()])
        st.caption("All three hypotheses of round 3 held. Both learning versions act earlier because they carry the attack "
                   "patterns; only v2, which also learns the legitimate look-alikes, stops freezing vendors by mistake. "
                   "Every hypothesis, the ones that failed, and the corrections made after independent reviews are in "
                   "the repository.")
    with experiment("Recall by meaning, in one paragraph"):
        st.markdown("**Recall by meaning:** Meko recognises a known scam told again in other words. On real "
                    "Meko, 56 of 56 rewrites of known scams were recognised [93.6-100 %] (by scam, 8 of 8 [63.1-100 "
                    "%]), with no false alarm on 56 "
                    "rewrites of legitimate changes (keyword search 41 to 52, with 9 to 13 false alarms; an exact "
                    "table none; round 20): 16 invented cases in English standing for ones an analyst confirmed (8 scams and 8 legitimate "
                    "changes), each rewritten once by another model "
                    "(gpt-oss-120b) in "
                    "seven languages. Against a crew that keeps doing it, "
                    "over 75 periods on the simulator with round 7's verdicts, a shared table lets **€370,107** through and "
                    "Meko **€0**, at the same friction (3.35 and 3.36 per period; round 16). On round 7's emails, a plain "
                    "vector table came within one email of Meko: 30 of 32 scams, with 1 false alarm (round 15); "
                    "in round 16 it also let nothing through. In the scoreboard, sharing stops 319 of 320 attacks "
                    "before the theft, against "
                    "305 alone.")

# ---------- the pilot's shadow run, on the visitor's own exports ----------
PILOT_PLAIN = {"email.bank_change_request": "the bank change was asked for by email"}    # from the change log: it reads no emails
def held_board(d: pilot.Decision) -> str:
    """A payment the rules keep out of the bank file, drawn like the agents' boards: what the files say about it, each
    reason with its weight, and whom to call. The files are the visitor's: every word of theirs is escaped."""
    e, held = html.escape, d.decision == "hold"
    limit, verb = (HOLD_AT, "holds a payment from") if held else (STEP_UP_AT, "asks for a call from")
    says = [PILOT_PLAIN.get(r) or play.PLAIN.get(r, r) for r in d.reasons]
    why = "".join(f"<li><span>{e(s[0].upper() + s[1:])}</span><em>+{weight_of(r)}</em></li>" for s, r in zip(says, d.reasons))
    call = (f"<small>Call back <b>{e(d.callback_number)}</b>, the number on file 60 days before the run"
            + (f" ({e(d.callback_note)})" if d.callback_note else "") + ".</small>" if d.callback_number else "")
    return ('<div class="mb files" role="group" aria-label="Why this payment waits"><div class="mb-in"><div>'
            f'<p class="mb-t">{e(d.vendor)}, invoice {e(d.invoice_no)}</p><ol>{why}</ol></div>'
            '<div class="mb-hub"><b>The agents\' rules</b>on your files</div>'
            f'<div class="mb-end"><div class="mb-g"><i style="width:{min(d.risk, 20) * 5}%"></i><u style="left:{limit * 5}%"></u></div>'
            f"<p>Risk {d.risk}: it {verb} {limit}.</p><strong>{to_the_cent(d.amount)} "
            f"{'held for a person' if held else 'waits for a call'}</strong>"
            f'<small>It was going to <i class="id">{e(d.iban)}</i></small>{call}</div></div></div>')


with pilot_tab:
    st.subheader("Which of your payments would the agents hold?")
    st.markdown("**Three exports from your ERP, no account, nothing stored.** The agents' rules say which payments to hold, "
                "which need a call first, and write the bank file without them.")
    whose = st.segmented_control("Whose files", ["The invented example", "My own files"], default="The invented example",
                                 key="pilot_whose", label_visibility="collapsed")
    if whose == "My own files":
        cols = st.columns(4)
        vendors = cols[0].file_uploader("vendors.csv", type="csv", key="pilot_vendors")
        changes = cols[1].file_uploader("changes.csv", type="csv", key="pilot_changes")
        payments = cols[2].file_uploader("payments.csv", type="csv", key="pilot_payments")
        callbacks = cols[3].file_uploader("callbacks.csv (optional)", type="csv", key="pilot_callbacks")
        st.caption("Please use invented or anonymised data: `python -m payee_sentinel.anonymize`, on your own machine, makes a "
                   "copy that gets the same decisions.")
    else:
        example = pilot.example_files()
        vendors, changes, payments = example["vendors.csv"], example["changes.csv"], example["payments.csv"]
        callbacks = example.get("callbacks.csv")
        st.caption("Hallberg Components GmbH pays 8 suppliers from June to November 2026, and one of them is taken over in "
                   "October.")
    if vendors is None or changes is None or payments is None:
        st.info("Upload vendors.csv, changes.csv and payments.csv to run the rules; callbacks.csv is optional. Up to "
                f"{pilot.MAX_ROWS:,} rows and 25 MB per file.")
    else:
        try:
            pilot_rep = pilot.run_shadow_files(vendors, changes, payments, callbacks)
        except ValueError as e:
            st.error(str(e))
        except Exception as e:      # anything else in a file, as a message and not a traceback
            st.error(f"These files could not be read ({type(e).__name__}: {e}): export them again as CSV.")
        else:
            for w in pilot_rep.warnings:
                st.warning(w)
            pilot_runs = pilot.runs(pilot_rep)
            if not pilot_runs:
                st.info("These files hold no payments to decide.")
            else:
                said = {"hold": "Held for a person", "call back first": "Call back first", "release": "Released"}
                tone = {"hold": "red", "call back first": "orange", "release": "green"}
                for col, d in zip(st.columns(len(pilot.DECISIONS)), pilot.DECISIONS):
                    with col.container(border=True, height="stretch", key=f"money_{tone[d]}_pilot"):
                        st.markdown(f"**{said[d]}**")
                        st.markdown(f":{tone[d]}[**{pilot_rep.count(d)}**]")
                        st.markdown(f":{tone[d]}[**{to_the_cent(pilot_rep.amount(d))}**]")
                flagged = [r for r in pilot_runs if pilot.held_back(pilot_rep, r)]
                run_at = st.selectbox(
                    "Payment run", pilot_runs, index=pilot_runs.index(flagged[0] if flagged else pilot_runs[-1]),
                    format_func=lambda r: f"{r:%a %d %b %Y}" + ("  (something held back)" if r in flagged else ""),
                    key="pilot_run")
                held = pilot.held_back(pilot_rep, run_at)
                sent = [d for d in pilot_rep.decisions if d.run_at == run_at and d.decision == "release"]
                st.markdown(f"**{len(sent)} transfer{'s' if len(sent) != 1 else ''} go in this run's bank file "
                            f"({to_the_cent(sum(d.amount for d in sent))}); {len(held)} "
                            f"{'stays' if len(held) == 1 else 'stay'} out of it.**")
                for d in held[:5]:
                    st.html(held_board(d))
                if held[5:]:
                    st.caption(f"And {len(held) - 5} more, with their reasons, in «Every payment, one row each», below.")
                st.download_button(
                    "Download this run's bank file (SEPA pain.001, without the payments held back)",
                    pilot.bank_file(pilot_rep, run_at), file_name=f"payment_run_{run_at:%Y-%m-%d}.xml",
                    mime="application/xml", key="pilot_bank_file")
                with st.expander("Every payment, one row each"):
                    st.dataframe(pilot.decisions_table(pilot_rep), hide_index=True)
                if pilot_rep.blocked_changes:
                    with st.expander(f"Bank changes the vendor-master agent would have blocked "
                                     f"({len(pilot_rep.blocked_changes)})"):
                        st.dataframe([{"vendor": b["vendor"], "changed": f"{b['changed_at']:%Y-%m-%d}",
                                       "new IBAN": b["new_iban"], "risk": b["risk"],
                                       "reasons": ", ".join(b["reasons"])} for b in pilot_rep.blocked_changes],
                                     hide_index=True)
                st.caption("An ERP export does not show portal logins, the emails themselves or other companies' cases, so this is "
                           "a floor. It is week 0 of [the pilot's plan](https://github.com/alessandrorodriguez881/payee-sentinel/"
                           "blob/main/docs/PILOT.md): from week 5 the same agents share one memory in your own Meko account, and "
                           "then they also know what your other agents saw and what other companies confirmed about each account.")
    with st.expander("How to prepare your files", icon=":material/help:"):
        st.markdown("The columns are in `docs/PILOT.md`, with the pilot this is the first step of. On your own machine, "
                    "`python -m payee_sentinel.anonymize` makes an anonymised copy of your exports that gets the same "
                    "decisions. The rules and weights are the agents' own (`payee_sentinel/agents.py`).")
