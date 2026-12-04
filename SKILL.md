---
name: weekly-status-report
description: 'Generates client-facing WEEKLY STATUS REPORTS as branded HTML email drafts. A one-time setup per client saves a profile (point of contact, internal CC, Power BI project). One weekly scheduled run then covers every configured client at once: it scans that week''s client meetings, reads the meeting recaps, scans client email and Teams chats, pulls hours from PM Reports in Power BI, and prepares a draft email for the user to review and send. Use when the user says "weekly status report for [client]", "set up a weekly status report", "generate the weekly status for [client]", "send [client] their weekly update", "run the weekly client status", or "run the weekly status for all clients". Do NOT use for per-meeting recaps (use client-meeting-recap), internal-only meeting summaries (use meeting-intel), scheduling meetings (use schedule-meeting), or a personal daily overview (use daily-briefing).'
cowork:
  category: communication
  icon: MailTemplate
metadata:
  pluginTitleId: T_f285202a-4f34-8a28-5144-5436a3332545
  publishedAt: "2026-12-04T21:51:16Z"
---

# Weekly Status Report

Produce a **client-facing weekly status report** for each configured client and prepare it as a clean, branded HTML email draft, grounded entirely in that week's meetings and correspondence, never invented.

This skill is **self-contained and portable**. It does not depend on any other skill and stores each user's settings in their own OneDrive profiles folder, outside the skill, so every teammate can set it up for their own clients.

**Everything is a draft.** This skill never sends email. It prepares drafts in the user's Outlook for them to read and send.

## When NOT to Use
- **A single meeting recap** → use `client-meeting-recap`.
- **Internal-only meetings** (all attendees share the firm domain) → use `meeting-intel`.
- **Scheduling / rescheduling** a meeting → use `schedule-meeting`.
- **A personal daily overview** of the user's own day → use `daily-briefing`.

---

## Two ways this runs

| Mode | Trigger | Scope |
|---|---|---|
| **Weekly batch** (the normal path) | One recurring scheduled task | Every client with a saved profile, in a single run |
| **On demand** | The user names a client | That one client |

There is **one** scheduled task, not one per client. The calendar is pulled once and filtered per client, so adding a client costs a filter, not a run.

---

## First-Run Setup (per client, one time)

Run setup when the user invokes the skill for a client with **no saved profile**, or when they say "set up", "reconfigure", or "change settings" for a client.

**Confirm every field. Never infer one silently.** Look things up first, then put **every field that will appear in the report** in front of the user to confirm or correct — the people on it as much as the recipients. This report goes out with the firm's name on it, so one extra question at setup is cheaper than a wrong name in front of a client. If a lookup finds no candidate for a field, still ask for it; do not leave it to be filled in later by inference, and do not draft while any field is unsure.

1. **Get the client name.** Take it from the request ("weekly status for **Acme**"). If absent, ask (`AskUserQuestion` with `options: []` for a free-text answer).
2. **Look up before asking.** Search recent calendar and email for that client to infer the **email domain**, the likely **point of contact**, and who from the firm is on the engagement (`SearchM365`, `ListMessages`, `SearchPeople`, `GetUserDetails`, `GetMyDetails`). Resolve, never guess or construct an address.
3. **Ask the canonical setup questions in one `AskUserQuestion` card**, in the order listed below. Ask every field on every setup; do not omit or combine questions based on inference. Use the listed labels and defaults, with real candidates you actually found as options. Where a lookup turned up no candidate, pass `options: []` so the user can type the answer. Never author an "Other" option; an empty options array is the free-text form. The action-item log URL and the monthly hour budget are the only conditional follow-ups: ask for each only after the user opts in.
   - **Point of contact** — the client recipients, all on the To: line. `multiSelect`; several client contacts is normal.
   - **Internal CC team** — who to copy. `multiSelect`.
   - **NetSuite project record filing email** — ask: *"What is the NetSuite project's email address for filing the report? This is an email address, not the project or record number."* It is the record's email dropbox, which files the sent report to that project record. It looks like `messages.0000000.00000000.0000000000@0000000.email.netsuite.com`. Pass `options: []` and have the user paste it from the NetSuite project record; never construct, correct, or infer one, and never resolve it with people tools. An empty answer means this project has no record email — save `""` so no later run asks again.
   - **Lead Consultant** — ask *"Who is the lead consultant?"* The name that appears on the report's People row.
   - **Project Manager** — the PM on the People row.
   - **Account Manager** — the third name on the People row. Offer a single "this engagement has no standing account manager" choice so the user can decline it explicitly rather than it being quietly blank.
   - **Action-item log link** — *No link* (default) · *Yes, include a link*. If yes, ask the user to paste the log's HTTPS URL; it may be in Smartsheet, Azure DevOps, or another service.
   - **Hours tiles** — *Show Est/Actual/% from PM Reports* (default) · *Leave hours off this client's report*.
   - **Managed services** — *No, a standard project* (default) · *Yes, track hours against a monthly budget*. If yes, ask for the **monthly hour budget** as a number (`options: []`); it differs per client, so never assume one.
   - **Outstanding Invoices** — *Leave it off* (default) · *Include open AR*.

   Resolve every chosen person to a real address (recipients) or full display name (People row) before saving.
4. **Pin the Power BI project.** Locate the firm's **PM Reports** model once, here at setup, with `SearchM365(sources=["powerbi"])`. Save the model id as `powerbi_report` and the row/project identifier this client's hours live under as `powerbi_project`. `powerbi_project` names **one project**, never the whole client: a client can have several projects, and the hours read must not mix them. When the engagement is managed services, put the candidate project in front of the user and confirm it is the managed services project before saving. **Do not defer this to the weekly run.** The Power BI connection is intermittent, so a failed or empty lookup is retried exactly as in *Pull project hours* (Generating a Report, step 6) before you conclude anything. If the project still cannot be found, tell the user and ask: *Try again now* (default) · *Save without the Power BI project for now* (the weekly run will look it up and write it back) · *Leave hours off this client's report*. Save `show_hours: false` **only** when the user picks that last option; never because a lookup failed.
5. **Save the profile** to `<client-slug>.md` in the user's profiles folder (location and format below).
6. **Make sure the weekly task exists.** Decide from the profiles folder, not from `GetScheduledPrompts` alone: that call may only show this session's tasks, so an empty result does not prove the task is missing. One task total, for all clients.
   - **`_schedule.md` exists in the profiles folder** → the task is already set up. Change nothing.
   - **No marker, and the profile just saved is the only client profile** → this is the user's first setup, so no weekly task can exist yet. Create it now (see *Scheduling*) and write the marker. Do not ask first, and do not skip it because existing schedules are not visible.
   - **No marker, but other client profiles exist** → these clients were set up before the marker existed. Call `GetScheduledPrompts`; if the batch task appears, write the marker and change nothing. If it does not, ask once: *"Do you already have the Friday weekly status run in Cowork's scheduled tasks?"* Yes → write the marker. No → create the task and write the marker.
7. **Confirm in plain language**: *"All set. Acme joins the Friday 9 AM run, and I'll have a draft waiting for your review, copying [CC team] and BCC'ing the NetSuite project record. You can also ask for it anytime with 'weekly status for Acme'."* Leave the NetSuite clause out when no record address was saved. When step 6 created the task, add: *"I also created the weekly Friday 9 AM run, which drafts a report for every client you set up."*

After setup, a report needs only the client name, or nothing at all on the batch run.

---

## Client Profiles

One file per client in the user's own OneDrive, at `Documents/Cowork/profiles/weekly-status-report/` (the **profiles folder**). Profiles live outside the skill, so they persist between runs, and sharing, updating, or deleting the skill never shares, overwrites, or removes them. A teammate who installs this skill starts with an empty profiles folder and runs their own setup. Create the folder if it does not exist.

**Reaching the profiles folder.** Read and write it with the file tools that reach the user's OneDrive; if those can't, use `CallGraph` on `/me/drive/root:/Documents/Cowork/profiles/weekly-status-report/{file name}:/content` (GET to read, PUT with `Content-Type: text/markdown` to save) and `/me/drive/root:/Documents/Cowork/profiles/weekly-status-report:/children` to list it. Never save a profile or `_schedule.md` inside this skill's own folder: profiles are each user's own, and the skill, which can be shared as a plugin link, must hold no client data.

**What counts as a client profile:** every `.md` file in the profiles folder except `README.md` and any file whose name starts with `_`. The batch run, and the "only client profile" check in setup step 6, use this definition. `_schedule.md` is the scheduling marker, not a client (see *Scheduling*).

**Migrating older profiles.** Earlier versions of this skill stored profiles in a `clients/` subfolder inside the skill. At the start of every run and every setup, look for `.md` files other than `README.md` in that `clients/` folder and in `Documents/Cowork/skills/weekly-status-report/clients/` (the older GitHub-installed copy), and copy each one into the profiles folder unless a file with the same name is already there. Never overwrite a file in the profiles folder, never delete the originals, and tell the user how many profiles were copied. After that, read and write only the profiles folder. The older copy's `clients/` folder disappears when that copy is deleted, so the copy has to happen first.

```markdown
---
client: Acme Corporation
domain: acme.com             # the client's own email domain
additional_domains:          # optional; outside advisors or a second company domain.
  - acmeadvisors.com         # a meeting or email qualifies on ANY of the domains listed here
point_of_contact:            # one or several client recipients, all on the To: line
  - Jane Smith <jsmith@acme.com>
internal_cc:
  - Chris Lee <clee@eidebailly.com>
  - Pat Ray <pray@eidebailly.com>
# NetSuite project record filing email (not the project/record number) - BCC'd on
# every draft so the sent report files itself to the project record. "" only when
# the user said this project has no record email:
netsuite_record_email: messages.0000000.00000000.0000000000@0000000.email.netsuite.com
action_item_log_url: ""    # optional HTTPS URL; shown under Open Action Items as "See the full action item log here"
# People row - all three are confirmed at setup, never inferred at run time:
lead_consultant: Dana Reed   # the lead consultant named on the report
project_manager: Chris Lee   # the PM named on the report
account_manager: Pat Ray     # third name on the People row; "" only when the user said there is none
powerbi_report: rpt_1        # PM Reports model id, pinned at setup
powerbi_project: ACME-2026   # the ONE project this report's hours are read for, never the whole client
# Section/field preferences:
include_invoices: false      # include the Outstanding Invoices section?
show_hours_by_task: false    # include the Hours by Task table (above Outstanding Invoices)?
hours_by_task_basis: billable  # Hours by Task counts billable time only
show_hours: true             # show the stat tiles? Changed only when the user asks; never by a run
managed_services: false      # true = three current-month tiles against monthly_budget_hours
monthly_budget_hours: 30     # only when managed_services is true; fixed per client, no rollover
logo_url: ""                 # optional https-hosted logo; "" = built-in wordmark. NEVER a data: URI
---
Optional notes about this engagement.
```

**Qualifying domains.** `domain` plus every entry in the optional `additional_domains` list are this client's **qualifying domains**, and they are what meetings and email are filtered on. Add `additional_domains` when people outside the client's own domain genuinely belong to the engagement, such as the client's outside advisors or accountants, or a second company domain. Only the user adds it: setup does not ask, and you never infer one. A profile with no `additional_domains` key qualifies on `domain` alone, which is the normal case.

If a setting needs to change, the user says so and you edit the profile. Do not try to infer preferences from previously sent mail.

**A run never rewrites a preference.** The only profile writes a run may make are the ask-once answers described below and the one-time Power BI discovery in *Pull project hours*. A failed read, an empty result, or a missing value is never a reason to change `show_hours`, `managed_services`, `include_invoices`, or the saved Power BI ids.

A profile saved before the People row was confirmed at setup may be missing `lead_consultant`, `project_manager`, or `account_manager`. When a run finds one missing, **ask for it once and write the answer back** — never render the report with an invented name or a silent blank where a person belongs. Older profiles spell the third name `sponsor`; the renderer still accepts that key, so rename it on the next edit rather than re-asking the user for a name they already gave.

The same applies to `netsuite_record_email` on a profile saved before that field existed: ask once, then write the answer back — including `""` when the user says there is none, so the question is never asked twice.

The same applies to `action_item_log_url`: when it is missing from an older profile, ask once whether the user wants a log link, then save the HTTPS URL or `""` for no link.

A profile with no `managed_services` key is a standard project: do not ask about it on a run. The user turns it on by asking, and then `monthly_budget_hours` is required. If `managed_services` is true and `monthly_budget_hours` is missing, ask once and write it back.

---

## Generating a Report

On the **batch run**, do step 1 once, then repeat steps 2 through 7 per client. On an **on-demand run**, do all of it for the one named client.

1. **Pull the week once.** The reporting window is the **7 days ending when the run starts**, in the user's local time zone: from this time one week ago up to now. Do not snap it to a calendar week or to Monday through Friday. A Wednesday run covers last Wednesday through this Wednesday morning, so it includes Monday's and Tuesday's meetings. The scheduled Friday 9 AM run covers last Friday 9 AM through this Friday 9 AM, so back-to-back weekly runs neither overlap nor leave a gap. If the user names a specific week or date range, use that instead. Call `ListCalendarView` **one time** for that window (`select` subject, start, end, organizer, attendees, isOnlineMeeting, onlineMeeting, isCancelled, showAs). Every client is filtered out of this one result, and the email and Teams scans in step 5 use the same window.

2. **Load the client's profile.** If none exists, run *First-Run Setup* instead.

3. **Filter to that client's meetings.** A meeting qualifies when **all** of these hold:
   - `isOnlineMeeting` is true, **and**
   - **at least one attendee's email domain is one of this client's qualifying domains** (`domain`, plus anything in `additional_domains`), **and**
   - it is not cancelled.

   An attendee on a qualifying domain is **required**. An internal call titled "Acme planning" with no attendee on any of those domains does **not** qualify, because that is the most likely way internal staffing or fee talk leaks into a client-facing email. Use the subject only to label meetings, never to qualify one.

   Cap at the **four** most recent qualifying meetings, and tell the user if you dropped any.

4. **Read the recap first, the transcript only if there is none.** For each qualifying meeting, in this order:
   - **Meeting recap or AI notes**, if the meeting has them. The default source, and enough on its own: it already carries the decisions, action items, and topics.
   - **Full transcript only when no recap exists**: `ListMeetingTranscripts(join_url=…)` then `GetMeetingTranscript(…)`. For a recurring series, pick the `transcript_id` whose `createdDateTime` is closest to that meeting's start.

   Never pull both for the same meeting.

   A recap's suggested follow-up tasks are written by Teams, not said by the people on the call. Treat them as candidates and apply the **Evidence Bar** before keeping any of them.

5. **Client email and Teams chats, always.** Every run scans both, for every client, with no setup question and no profile switch. A legacy `scan_email` key in an older profile is ignored.
   - **Email:** call `ListMessages` once on the Inbox for mail from the client's qualifying domains, and once on Sent Items for mail the user sent to them, both for the reporting window. Sent mail matters: it is often where an item was already delivered. Do not also call `SearchM365` for the same thing.
   - **Teams chats:** one pass over the user's Teams chat messages for the reporting window, keeping only chats where at least one participant is on a qualifying domain. Use the Teams chat tools available in Cowork. A chat with no participant on a qualifying domain is never used.

6. **Pull project hours.** Read this client's **Estimated Hours**, **Actual / Billable Hours**, **% of Estimate**, and estimated completion date directly from the `powerbi_report` and `powerbi_project` saved on the profile. This is a direct read, not a search: the discovery happened at setup.

   **Managed services (`managed_services: true`):** read **month-to-date hours for the `powerbi_project` project only**, from the 1st of the current calendar month through today. Do not read Estimated Hours, % of Estimate, or the completion date, and do not add other projects for the same client. Note today's date as `hours_as_of`: time entered late is not counted yet, so the report shows when the hours were pulled. Pass `monthly_budget_hours` from the profile as is. No rollover from earlier months, and no month-end projection.

   If the profile has no `powerbi_report` yet (an older profile, or setup could not find it), do the discovery **once** with `SearchM365(sources=["powerbi"])`, then **write both ids back to the profile** so no later run repeats the search. Never fabricate hours.

   **If the read fails, retry. Never drop the tiles.** The Fabric connection behind Power BI is intermittent, and trying again usually works. Treat an error, a timeout, an empty result, or a result without this project's row as a **failed read**, never as "this project has no hours".
   - **Round 1:** retry the same read, up to 3 attempts in a row.
   - **Round 2, later:** if all three fail, refresh the connection by re-locating PM Reports with `SearchM365(sources=["powerbi"])`, without overwriting the saved ids. Set this client's hours aside and carry on: on a batch run, finish the other clients first; on demand, finish the extraction in step 7 first. Then make up to 3 more attempts just before rendering. The pause in between is what usually clears it.
   - **Still failing:** render with `"hours_error": true` and no hours values. The renderer swaps the tiles for a highlighted notice telling the user that the Power BI connection encountered an error, and to either delete the notice and send the report without hours, or run the report again in Cowork. Keep `show_hours` exactly as the profile has it.
   - **Never** set `show_hours: false`, in the content JSON or on the profile, because a read failed, and never fill a tile with a guessed or remembered number. The renderer fails the build when the tiles are on, every hours value is blank, and `hours_error` is not set, so a silent blank cannot ship.
   - If the refresh in round 2 cannot find the saved `powerbi_report` at all (the model may have been renamed or moved), keep the saved ids, use `hours_error`, and tell the user in the closing message to say *"reconfigure [client]"* so the project can be re-pinned.

   **Hours by Task (`show_hours_by_task: true`).** Also read billable hours grouped by project task for the `powerbi_project` project, for the **last fully completed Sunday–Saturday week** (on a Friday run, the week that ended the previous Saturday). Source: the PM Reports semantic model, `'DW FactNetSuiteTimeEntry'[DURATION]` summed by `'DW DimProjectTask'[TASK_NAME]`, filtered to `'DW DimProject'[PROJECT_FULL_NAME] = powerbi_project`, `'DW FactNetSuiteTimeEntry'[IS_BILLABLE] = "Yes"`, and `'DW FactNetSuiteTimeEntry'[DATE]` within that week. Sort by hours descending and drop zero rows. Pass it as `hours_by_task` with `period` (e.g. "October 11 - 17, 2026") and the rows; the renderer totals them. If the read fails or returns no rows, omit `hours_by_task` so the section drops — never invent hours. Task names are shown exactly as NetSuite has them.

7. **Extract, build, and draft.**
   - If there are no qualifying client meetings, set the Project Summary to **"No client meetings were held during the reporting week."** Do not skip the report. Still use the email and chat scans and the available hours, invoices, risks, and action-item log link; do not imply those facts came from a meeting.
   - Otherwise, read the week's meetings, email, and Teams chats **oldest to newest** and extract progress, decisions, and action items, applying the **Evidence Bar**, the **Client-Safety Rules**, and the **Brevity and Plain Language** caps below. Consolidate topics that repeat across meetings. Next steps belong in the action items, each with a named owner; the single forward-looking date goes in `next_checkpoint`.
   - When `action_item_log_url` is set, pass it in the content JSON; the renderer shows **"See the full action item log here"** linked to that URL directly under the Open Action Items. Never invent or search for a log URL.
   - Fill the People row from the profile's `lead_consultant`, `project_manager`, and `account_manager`. If any of the three is missing, **ask once** (`AskUserQuestion`) and write the answer back to the profile before drafting. Never invent a name here.
   - Write the facts to a content JSON (schema in *Branding & Formatting*) and run `python scripts/build_report.py <content.json> working/<client-slug>.html`. Do **not** hand-write or restyle the HTML.
   - `CreateDraftMessage` to the point of contact, CC the internal team, and **BCC the profile's `netsuite_record_email`** so the report files itself to the NetSuite project record when the user sends it. `CreateDraftMessage` supports `bcc`, so use BCC and the client never sees the address; fall back to the CC line only if a BCC cannot be set. Skip it entirely when the profile has none. `body_file_path` points at the rendered file. **Draft only. Never send.**
   - Subject line: **`Weekly Status Update | [Client] | [Report date]`**.
   - **Check the stored draft before moving on.** Read it back with `QueryGraph` on `/me/messages/{id}?$select=subject,toRecipients,ccRecipients,bccRecipients,body` and confirm: the subject matches the format above; To, CC, and BCC match the profile; the People row matches the profile; the hours match what was read, or the connection-error notice is there; every bullet and action item is within the word caps and traces to this week's meetings, email, or chats under the **Evidence Bar**; every action item has a named owner. If anything fails, fix the content JSON, rebuild, create a corrected draft, delete the faulty one, and check again, up to three rounds. Anything still failing goes in the closing message.

8. **Always draft the weekly report.** Create a report for every client with a saved profile, whether or not a client meeting qualified that week. A no-meeting report still includes available weekly data and explicitly says no client meetings were held.

9. **Close the batch** with one short message naming which clients have drafts waiting, and one line per client on the draft checks: passed, or what still failed. For any client whose hours could not be read, say so plainly: its draft carries the Power BI connection-error notice, which must be deleted before sending, or the report run again with *"weekly status for [client]"* (then delete the older draft).

---

## Evidence Bar

Missing a small item is acceptable. Telling a client something that was never agreed is not. **When in doubt, leave it out.** An empty section is dropped from the report, and that is a fine outcome.

- **Action item:** only when a named person committed out loud, in their own words (*"I'll send the check formats"*). A topic that was discussed, a suggestion, or an idea someone floated is not an action item. If nobody took it on by name, it is not an action item: drop it. Never write `Owner: TBD`.
- **Decision:** only when the people on the call agreed to it (*"let's go with the UI"*). An option still under discussion is not a decision.
- **Work completed:** only what someone said is done.
- **Risk:** off by default. Include one only when someone on the call explicitly raised a concern about schedule, budget, or go-live. Testing still in progress, configuration not yet done, or a decision still pending is normal project progress, not a risk.
- **Latest word wins.** When a later meeting or email changes, completes, or reverses an earlier item, the later one replaces it. If someone changed their approach, report the new one or nothing. Anything already delivered, including by email, comes off the action list.
- **Recap follow-ups are leads, not facts.** Keep one only if the recap's notes show a named person committing to it. If they do not, drop it.

## Client-Safety Rules

The output is client-facing and must be safe to send directly to a client. Always:
- **Exclude** internal opinions, resourcing and staffing, internal fee or scope disputes, and any speculation. (An **Outstanding Invoices** summary of what the client already owes *is* client-facing and may be included when the profile opts in.)
- **Never invent information.** If something is unclear, omit it.
- Every action item has a **named owner**. No owner means the item is left out (see the Evidence Bar).
- If a due date is not stated, **omit** it. Do not guess.
- **Consolidate** repeating topics across meetings.
- Prefer **fewer, clearer** items over exhaustive lists.

---

## Brevity and Plain Language

The reader is a controller or an owner, not a consultant, and is reading between meetings. A report that is defensible line by line and unreadable as a whole is a failed report. `build_report.py` **fails the build** rather than shipping one:

| Limit | Cap |
|---|---|
| Work Completed | 3 items |
| Decisions | 2 items |
| Open Action Items | 3 items, each with a named owner |
| Risks | 1 item, and none by default |
| Any bullet, action item, or the checkpoint line | **20 words** |
| Project Summary | 40 words (two short sentences) |
| Risk and mitigation, counted separately | 30 words each |

When a build fails on these, **cut and tighten the copy — never raise a cap.** Write to the cap from the start rather than drafting long and letting the renderer reject it. The detail you drop is not lost: it lives in the working email threads, which is where a client goes looking for it.

**Third person, past tense** for finished work. See *Voice*.

**Lead every bullet with the outcome, not the mechanism.** Write *"Check migration fixed — 58 checks move to the correct account this week"*, not *"Diagnosed the migrated check import: 58 checks were posted against the main account rather than the sweep account, and because Business Central will not reverse an entry tied to a check ledger entry…"*. Same fact, a quarter of the words, and the reader has the point by the fourth one.

**Write so a non-technical reader gets it first time.** No part, lot, or heat identifiers; no internal system or entity names; no figures carried to the penny — round them (*about $212K*, not *$212,433.09*). The renderer prints `STYLE:` warnings when it spots these. Those are warnings, not errors, because the odd identifier is genuinely necessary and a false positive must never block a client draft — read them and tighten the copy.
- **Domain scoping.** Only include content tied to this client's qualifying domains. Never let one client's material reach another's report, which matters more on a batch run where several clients are in flight at once.
- Ground every line in a recap, transcript, note, or email. If the source is ambiguous, summarize conservatively or leave it out.

---

## Output Format (v4 "Dashboard" layout)

A navy hero header, a row of KPI stat tiles, and airy overline sections. In order:

**Hero header (navy)** — logo plus "Weekly Status" tag; the eyebrow "Project Status Update" ("Managed Services Update" when the profile sets `managed_services: true`); the **[Client Name]** reversed out in white; and the report date.

**Stat tiles** (four) — **Est. Hours**, **Actual Hours**, **% of Estimate** (navy tile, green number), **Est. Go Live** (short form, e.g. "Aug 3"). The first three come from PM Reports; a tile shows a dash when that one value is unavailable. When the whole Power BI read failed after retries, a highlighted **Power BI connection error** notice takes the tiles' place instead (see *Pull project hours*). There is no budget bar: a percentage-width fill bar cannot survive the mail pipeline (see *What the mail pipeline does to this HTML*), and the **% of Estimate** tile already carries the number.

**Managed services stat tiles** (three, when the profile sets `managed_services: true`) — **Monthly Budget**, **Used This Month**, **Remaining** (navy tile, green number), for the current calendar month only, with a small **Hours as of [date]** line beneath. Used This Month turns red when it is over the budget, with no other wording; Remaining then shows 0.

**People row** — Project Manager, Lead Consultant, Account Manager, each taken from the profile where it was confirmed at setup.

**Project Summary** — one or two sentences on the week's focus. On managed services the heading reads **Current Status**; the content and the 40-word cap are the same, and it is still the `summary` field.

Then these overline sections, skipping any with nothing explicit to report:
- **Work Completed** — up to **3** accomplishments (green bullets).
- **Decisions** — up to **2**; explicit decisions only.
- **Open Action Items** — up to **3**, `☐ [item] (Owner: [Name])`. When configured, a **"See the full action item log here"** link to the client's action-item log sits directly under the items. Then one bold **Next checkpoint:** line drawn from `next_checkpoint`. The section still appears when the log link is the only thing in it.

  **This is also where next steps go.** There is no separate Next Steps section. It duplicated this list one for one — the same four commitments appeared in both on a real report — so the two were merged into a single owned list. A `next_steps` array in an older content file is folded in here automatically; any entry without a named owner then fails the build.

**Risk / Mitigation** — a highlighted card; normally absent. At most **1** risk, and only one someone on the call explicitly raised, with a mitigation if known.

**Hours by Task** (only when the profile sets `show_hours_by_task: true`) — a two-column table, *Project Task | Hours*, with a **Total Hours** row, for the last completed Sunday–Saturday week, billable hours only. A one-line note names the week. Sits directly above Outstanding Invoices.

**Outstanding Invoices** (only when the profile opts in) — open AR for the project: *Invoice, Date, Days Open, Amount Due* plus a **Total Due** row, with the standard late-fee and Online Bill Pay note. The red note above the table says payments must be current to complete the Go-Live phase; on managed services, which has no go-live, it instead says invoices must not be more than 30 days past due to stay in good standing, matching the managed services agreement. The renderer picks the wording from `managed_services`. Populate from billing or AR data. Never invent invoice figures.

Close with **Regards,** and the sender's signature block; the firm line is plain **Eide Bailly**, with no legal suffix (see *Firm name* under Branding & Formatting).

---

## Branding & Formatting (deterministic renderer)

The look is fixed and produced the **same way every time** by the bundled renderer. Never hand-write or restyle the email HTML.

**How to render:** write the facts to a content JSON, then run `python scripts/build_report.py <content.json> working/<client-slug>.html`. The script loads `templates/weekly-status-template.html`, places the logo, formats bullets, checkboxes and invoices, escapes the text, drops empty sections, and exits with an error if any placeholder is left unfilled. Pass the file to `CreateDraftMessage` as `body_file_path`.

Add `--wordmark` to force the text mark even when `logo_url` is set — it previews what a recipient blocking remote images will see.

**content.json schema** (all keys optional except `client`, `report_date`, `signature`):
```json
{
  "client": "Acme Corporation", "report_date": "July 24, 2026",
  "logo_url": "",
  "est_hours": "120", "act_hours": "47.5", "pct_estimate": "40%",
  "completion_short": "Aug 3", "completion_label": "Est. Go Live",
  "show_hours": true, "hours_error": false,
  "managed_services": false, "monthly_budget_hours": "30", "month_hours_used": "12.5", "hours_as_of": "October 9, 2026",
  "pm": "…", "lead_consultant": "…", "account_manager": "…", "sponsor_label": "Account Manager",
  "summary": "one or two sentences",
  "action_item_log_url": "https://...",
  "work_completed": ["…"], "decisions": ["…"],
  "action_items": [{"text": "…", "owner": "Name"}],
  "next_checkpoint": "Weekly status call, Wednesday September 2 at 11:00 AM ET",
  "risks": [{"risk": "…", "mitigation": "…"}],
  "hours_by_task": {"period": "October 11 - 17, 2026", "rows": [{"task": "Execute", "hours": "6.75"}], "total": "6.75"},
  "invoices": {"rows": [{"invoice": "…", "date": "…", "days": "30", "amount": "$5,250.00"}], "total": "$10,500.00"},
  "signature": {"name": "…", "title": "…", "firm": "Eide Bailly", "email": "…", "phone": "…"}
}
```
- `pct_estimate` takes either `"40%"` or `"40"`; the renderer normalizes it to `"40%"`.
- `completion_label` and `sponsor_label` are the two captions that change by engagement type. They default to **Est. Go Live** and **Account Manager**; set them only when a project genuinely uses different words (e.g. `"Est. Completion"`, `"Project Sponsor"`).
- `account_manager` is the third People-row name. The legacy key `sponsor` is still read, so profiles written before the relabel keep working.
- `managed_services: true` swaps the four tiles for Monthly Budget, Used This Month, and Remaining. The renderer computes Remaining and the red. `hours_as_of` is required whenever `month_hours_used` is set, and the build fails without it. `est_hours`, `act_hours`, `pct_estimate`, and `completion_short` are ignored in this mode. It also relabels the header to **Managed Services Update** and the summary heading to **Current Status**, and swaps the invoice note's go-live wording for the good-standing wording, even when `show_hours` is false.
- Omit any hours value you could not read and the tile shows a dash. Omit or empty any content list to drop that whole section. Omit `invoices` to hide that section. Omit `hours_by_task` (or give it no rows) to hide the Hours by Task table; `total` is optional and is computed from the rows when left out.
- `show_hours` is copied from the profile as is. When the tiles are on and the Power BI read failed after the retries in *Pull project hours*, set `"hours_error": true` and leave the hours values out: the tiles become the connection-error notice. With the tiles on, every hours value blank, and no `hours_error`, the build fails.
- `next_checkpoint` renders as one bold line under the action items. Omit it and the line disappears; the action-items block still renders for the checkpoint alone if there are no open items.
- `action_item_log_url` is optional; when present, it must be an HTTPS URL and renders directly under the Open Action Items as **"See the full action item log here"**. Omit it or use `""` to hide the link.
- `next_steps` is retired. It is still accepted and folded into `action_items`, but write next steps straight into `action_items` with an owner. A bare-string next step has no owner, so it fails the build.
- An action item with no owner, or an owner of `TBD`, fails the build. Drop the item rather than inventing an owner.
- Never fabricate figures. Leave a value out rather than guessing.
- `logo_url` is optional and must be `https://`. Omit it and the renderer draws the text wordmark; `data:` and `cid:` are both rejected outright (see *The brand mark* — neither can render).
- `signature.firm` is plain **`"Eide Bailly"`** — never a legal suffix. See *Firm name* below.

**Firm name — no legal suffix on this report.** Under the firm's alternative practice structure, a weekly status email is body copy, not a signatory document, so it never names a legal entity. `signature.firm` is plain **"Eide Bailly"** and the footer band reads *Eide Bailly · Technology Consulting*. The formal entity for advisory / Technology Consulting work, **Eide Bailly Advisory LLC**, belongs only on documents with signatory lines — SOWs, sign-offs, engagement letters, invoices. **Eide Bailly LLP** is the CPA / audit & attest entity and must not appear on this report, including on runs with the **Outstanding Invoices** section on: that section summarizes invoices, it is not the invoice document. Never add a suffix a profile did not supply, and never reintroduce "Eide Bailly LLP" into the template, the renderer, or a profile.

**Design reference (baked into the template, do not restyle):** 600px table-based, Navy `#0E172D` hero and footer, green accents `#6EDC82` and `#43A862`, Stone White `#F6F6F6` tiles and cards, amber `#E6A23C` risk accent, Segoe UI headings and Calibri body, **square corners throughout**. To change the look for **all** clients, edit the template and the renderer, never the per-run output.

---

## What the mail pipeline does to this HTML

**Read this before touching the template.** The draft pipeline rewrites the HTML on the way into Outlook. It once silently destroyed the layout — the 600px white sheet lost its width and background and ran the full width of the reading pane, the four stat tiles lost their 25% columns, the bullet gutters collapsed, and the budget bar became an empty grey strip. Nothing was wrong with the design; the markup carrying it was being deleted in transit.

Two rules. Break either and the email looks fine in the rendered file and wrong in the recipient's inbox:

1. **Never carry layout in an HTML attribute.** `width=`, `height=`, `bgcolor=`, `cellpadding=`, `cellspacing=`, `border=`, `valign=`, and `align=` on a `<table>` are all stripped. Put every one of them in the inline `style` instead — `width:600px`, `width:25%`, `width:18px`, `background-color:`, `vertical-align:top`. Use `border-collapse:collapse` in place of the stripped `cellspacing="0"`.
   - Two exceptions that do survive: **`align=` on a `<td>`** (that is what centres the sheet), and **`width`/`height`/`border` on an `<img>`**.
2. **Never use `border-radius`, `max-width`, `overflow`, `mso-*`, or `-webkit-`/`-ms-` properties.** Each is discarded on its own, and **two of them in the same `style` attribute make the sanitizer throw away the entire attribute**, taking every valid declaration with it. That is the exact mechanism that erased the sheet's width and background: `width:600px;max-width:600px;background-color:#FFFFFF;border-radius:14px;overflow:hidden;border:1px solid #E4E7EC;mso-table-lspace:0pt` arrived as `style=""`. Square corners are the design, not a compromise.

`build_report.py` enforces both rules on every render (`check_survivable`) and fails the build rather than shipping a report that will fall apart in transit. If it stops you, fix the markup — do not weaken the check.

**Verifying a template change end to end.** The rendered file is not evidence; only the stored draft is. Create a throwaway draft with `CreateDraftMessage`, read the body back with `QueryGraph` on `/me/messages/{id}?$select=body`, and confirm no `style=""` appears and the sheet still says `width:600px`. Then delete the test draft.

**The brand mark.** The hero band shows the real `assets/eb-logo.png` **only when the profile sets `logo_url`** to an https-hosted copy. With no `logo_url` it draws a live-text wordmark. That is not a stylistic preference — it is the only route that works, and the two alternatives were tested to destruction on this tenant:

- **`data:` — stripped.** `<img src="data:image/png;base64,…">` arrives in the draft with no `src` at all and shows a 118×53 empty box. The renderer rejects a `data:` `logo_url` outright.
- **`cid:` — survives, but cannot be bound.** A `cid:` src passes through the pipeline intact, so it looks promising. Binding it needs `POST /me/messages/{id}/attachments` with `isInline: true` and a `contentId`. **Raw Graph POST is refused** — the platform forces the dedicated tool for any path that has one — and the dedicated tools (`AddDraftAttachments`, `UploadAttachment`) expose neither field. Passing the attachment inline to `POST /me/messages` is refused the same way. An unbound `cid:` renders as an empty box exactly like `data:` did. The renderer rejects a `cid:` `logo_url` too, so nobody re-derives this.
- **`https:` — works.** Host the PNG at a public https URL and set `logo_url`. An `<img>` with an https `src` passes through the pipeline intact, `width`/`height` attributes and all — re-confirmed against a live draft. The `alt` text is styled white/semibold so a recipient who blocks remote images sees clean type rather than a broken box.

An email hand-composed in Outlook can carry the mark as a `cid:` inline attachment, because Outlook binds the content-id itself at compose time. That is not a route this skill can take: the binding call is unavailable here (above), so `https` or the wordmark are the only two options for a generated draft.

**The wordmark is a real fallback, not a placeholder — keep it well-made.** It is sized to the logo's **53px** so the navy hero band keeps its height (a bare text node collapses it ~19px and makes the header squat, unbalancing the "Weekly Status" tag opposite). It carries **no rule of its own**, because the template already draws the full-width `#6EDC82` divider at the foot of the hero — a second short rule there reads as a stray underline. Run with `--wordmark` to force it even when `logo_url` is set, which previews what an images-blocked recipient sees.

---

## Voice

Write as the **sender** (resolve their name with `GetMyDetails` for the sign-off). Professional, concise, plain language, short sentences. No jargon, no buzzwords, no hype. The client is the focus.

**Third person only. Never "we", "our", "us", "I", "my", "you", or "your"** anywhere in the report copy: summary, work completed, decisions, action items, risks, and the checkpoint line. Refer to people by name or role ("the AmTex team", "Jake", "Eide Bailly"). `build_report.py` fails the build on any of these words.

**Past tense for anything that happened.** Work completed and decisions describe finished events. Lead with the thing that was done and use the passive, or name the actor:
- Not *"We completed a production order demonstration."* Write *"A production order demonstration was completed."*
- Not *"We decided to go with the UI."* Write *"The team agreed to proceed with the UI."*
- Not *"Next week we move to the finance walkthrough."* Write *"The finance walkthrough is scheduled for next week."*

Open action items and the next checkpoint look forward, so they stay in future tense with a named owner, still in third person: *"Jake will send the item master template."*

---

## Scheduling

**One task, not one per client.** Create it with `SetupScheduledPrompt` the first time any client is configured, weekly on **Friday at 9:00 AM** local unless the user asks for another time. Setup step 6 decides whether to create it; follow that rule rather than stopping to ask on a first setup.

- Make the task description self-contained: it should say to run the weekly status report for **every client with a saved profile**, per this skill, preparing a draft for each.
- Do not name clients in the schedule. The run reads them from the profiles folder, so adding a client never means touching the task.
- **Write the marker every time the task is created or confirmed.** Save `_schedule.md` in the profiles folder with the schedule, so later setups know the task exists even when `GetScheduledPrompts` cannot see it. Two batch tasks would produce two sets of drafts, and the marker is what prevents that.

  ```markdown
  ---
  weekly_task: Friday 9:00 AM
  recorded: 2026-10-20
  ---
  The weekly status report scheduled task exists. Delete this file if the task is deleted.
  ```
- To change or pause it, `GetScheduledPrompts` then `EditScheduledPrompt`, and update `weekly_task` in the marker. If the user deletes the task, delete the marker too, so the next setup recreates it.

Scheduled runs are safe unattended because the skill only ever drafts.

---

## Guardrails
- **Draft only.** This skill has no send path. Prepare the email; the user sends it.
- **Ground everything** in retrieved recaps, transcripts, notes, and email. Never fabricate progress, decisions, owners, or dates. Apply the Evidence Bar: when in doubt, leave it out.
- **Client-appropriate only.** Apply the Client-Safety Rules to every line.
- **Domain scoping.** Only content tied to this client's qualifying domains. An extra domain widens one client's report, never the boundary between clients: never leak another client's material.
- **Resolve recipients** with people tools. If a name has multiple matches, confirm before saving.
- **The NetSuite record address is a machine dropbox, not a person.** BCC it (CC only if a BCC cannot be set), never put it on the To: line, and never look it up with people tools. Copy it verbatim from the project record — a mistyped address silently files nothing.
- **Confirm, don't infer.** Every field that reaches the report — recipients, CC, and the People row — is confirmed with the user at setup. If a value is missing or uncertain at run time, ask once and write it back to the profile rather than guessing or shipping a blank.
- **Retrieve once.** One calendar pull per run, one source per meeting, one Inbox query, one Sent Items query, and one Teams chat pass. Retrieval is what this costs to run. The one exception is a **failed** Power BI read, which is retried as *Pull project hours* describes; a successful read is never repeated.
- **A failed read is never a preference.** Hours that could not be read become the connection-error notice, not hidden tiles, and nothing about the failure is saved to the profile.
- **Portable.** Keep settings in the profiles folder, never in the skill, and keep the skill free of personal data and of references to other skills, so it can be deployed across the team.
