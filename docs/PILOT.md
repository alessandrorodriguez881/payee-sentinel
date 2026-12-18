# A pilot with an accounts-payable team

What a team that pays suppliers would do to try Payee Sentinel, in three stages. The first one needs nothing but three
files and an hour, and nothing leaves the team's machine.

## Week 0: a shadow run on your own exports (an hour, offline)
Export these 3 files from your system (SAP, Sage, NetSuite, Xero…), as CSV files in one folder (columns below; commas,
semicolons or tabs; UTF-8, UTF-16 or Windows-1252; up to 50,000 rows a file, so a longer export goes a quarter at a
time):
- the supplier list, as the vendor master holds it today: id, name, country, IBAN, phone, email;
- the log of changes to their details, with the old value, the new value, when and through which channel (portal,
  email, phone or a user in the ERP). Most ERPs keep one; in SAP, for example, the change documents of the vendor
  master;
- the last 6 months of payments: invoice, vendor, payment run, amount, IBAN;
- and, if the team logs its call-backs, that log too: who was called, on which number, and what they said.

The first row of each file names its columns, in any order; other columns are ignored. An invented example of each
file is in `data/pilot_example/`.

| File | Columns | Optional columns |
|---|---|---|
| `vendors.csv` | vendor_id, name, country, iban, phone, email | |
| `changes.csv` | vendor_id, field (`iban`, `phone` or `email`), old_value, new_value, changed_at, channel (`portal`, `email`, `phone` or `erp`) | holder: the account holder a bank change names |
| `payments.csv` | invoice_no, vendor_id, run_at, amount, iban | invoice_sender: the address the invoice came from |
| `callbacks.csv`, if any | vendor_id, at, number, result (`confirmed`, `denied` or `no_answer`) | number_source (`file`, `policy` or `request`): where the clerk took the number |

Dates are read as `2026-10-07` or `2026-10-07 14:05`; amounts in euros, with a decimal point or a decimal comma.

**Before you share a run, or try the public demo on real exports, anonymize them** on your own machine:
`python -m payee_sentinel.anonymize <folder> <out>`. Every name, IBAN, phone number, e-mail address, vendor id and
invoice number becomes a stand-in, the same one in every file; the countries, dates, channels, call-back results and
amounts stay as they are (`--scale 0.5` multiplies every amount by one factor). It then runs the shadow run on both
folders and checks that every payment gets the same decision. The key back to the real values is written next to the
out folder, not in it: share only the folder.

Then run `python -m payee_sentinel.pilot <folder> --out report` and read `report/pilot_report.md`. It needs no key, no
Meko and no network. It shows:
- which payments the agents would have held, and which they would have released only after a call-back to the
  number on file 60 days before the run, as the policy says;
- which bank changes the vendor-master agent would have blocked;
- where the change log does not explain today's vendor master;
- for each payment run, the SEPA file for the bank (pain.001), with only the payments the agents released. A held
  payment is not in it, so it cannot reach the bank by mistake. `held_back.csv` lists what stayed out, and why.

The rules, weights and thresholds are the agents' own (`payee_sentinel/agents.py`). The vendor history goes into the
agents' ledger (`payee_sentinel/ledger.py`), so the number to call comes from an "as of" query, not from today's
vendor master.

**The example** in `data/pilot_example/` is invented: 8 vendors and 74 payments from June to November 2026.
- It holds 1 payment: EUR 42,180 to Lithuania. A supplier's phone and email had changed in the portal at night, a new
  IBAN arrived by email the next morning, and the clerk's call-back went to the new phone.
- It sends 1 payment to a call-back first: a German supplier's legitimate move to a Dutch bank.
- It releases the other 72.

## Weeks 1-4: shadow mode, live
Run it before each payment run, beside the controls the team has today. For each flag, a person records whether it was
real or legitimate. What gets measured:
- call-backs per payment run, the friction the team feels;
- holds, and how many were real;
- the minutes each review takes.

Nothing is blocked yet.

## Weeks 5-8: the agents, with shared memory in Meko
- **Connect the channels:** the supplier portal's login and contact-change events, and the accounts-payable inbox,
  read-only.
- **Shared memory:** the portal and inbox agents write what they see to Meko, and the vendor-master and payment
  agents search it before they act, as in the demo.
- **Patterns:** a person approves each confirmed pattern before it reaches every agent, and can take it back.
- **A second company:** optionally, a company that pays some of the same suppliers joins as a consortium. It shares
  only keyed fingerprints of the attackers' accounts, phones and devices, each record signed (rounds 5 and 8 in
  `docs/RESULTS.md`).

## What success looks like
Agreed with the team before week 1. For example:
- no payment to a changed account without a call-back to the number on file 60 days before;
- friction at or under an agreed number of call-backs per payment run;
- every hold explained by its decision trace in under five minutes.

## What the team gives, and what it costs
- **Time:** an accounts-payable lead, about two hours a week, and the person who approves patterns.
- **Data:** the exports above, and from week 5 read access to the portal's logs and the inbox.
- **Cost:** the shadow run costs nothing. Weeks 5-8 run on Meko's free plan or on Meko local, which keeps the memory
  on the company's own machines (round 13). The language model is optional.

## Limits, said plainly
- An ERP export shows only part of what the agents see: no logins, no emails, no other company's cases. The shadow run
  is a floor for what the agents would catch, not a measurement.
- The weights were set and measured on invented attacks (`docs/RESULTS.md`). A pilot is where real data would test
  them.
- Vendor contact details can be personal data of the supplier's staff. The shadow run keeps them on the team's
  machine, and Meko local keeps them in-house later.
