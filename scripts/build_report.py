#!/usr/bin/env python3
"""Render a Weekly Status Report email from a content JSON, using the bundled template.

v3 renderer. Same CLI and the same content.json schema as v2.

WHAT CHANGED IN v3, AND WHY
---------------------------
The draft's layout was collapsing in Outlook: the 600px white sheet lost its width
and background and ran the full width of the reading pane, the four stat tiles lost
their 25% columns, the bullet gutters collapsed, and the budget bar rendered as an
empty grey strip.

None of that was a design problem. The mail pipeline REWRITES the HTML on the way
into the draft, and it was silently deleting the markup that carried the layout:

  * Every presentational ATTRIBUTE is stripped: width=, height=, bgcolor=,
    cellpadding=, cellspacing=, border=, valign=, and align= on a <table>.
    (align= on a <td> is the one that survives - that is what centres the sheet.)

  * A handful of CSS properties are discarded: border-radius, max-width, overflow,
    mso-*, -webkit-*, -ms-*. Worse, when two of them appear together in one style
    attribute the sanitizer throws away the ENTIRE attribute. The sheet table
    carried "width:600px;max-width:600px;background-color:#FFFFFF;border-radius:14px;
    overflow:hidden;border:1px solid #E4E7EC;mso-table-lspace:0pt" and came back as
    style="" - which is precisely how a 600px branded sheet became an unstyled,
    full-width page.

So v3 keeps every layout value in inline CSS the sanitizer preserves, uses
border-collapse:collapse in place of the stripped cellspacing="0", and drops the
rounded corners and the budget bar. check_survivable() below enforces this on every
render so the regression cannot come back unnoticed.

Usage:
    python scripts/build_report.py <content.json> <output.html> [--wordmark]

Deterministic: the same content always yields identical HTML, so every report looks
the same. The template, logo, and all styling live in the skill - this script only
substitutes content into the placeholders and drops sections that have no content.

content.json schema (all keys optional unless noted):
{
  "client": "Acme Corporation",            # required
  "report_date": "July 24, 2026",          # required
  "logo_url": "https://...",                # optional https-hosted logo; omit -> text
                                            # wordmark. NEVER a data: URI (stripped by
                                            # the mail pipeline -> empty box)
  "est_hours": "120", "act_hours": "47.5", # from PM Reports (Power BI); omit -> shown as "-"
  "pct_estimate": "40%",                    # "% of Estimate" tile; a bare number is
                                            # accepted and normalized to "40%"
  "show_hours": true,                       # false -> drop the four stat tiles entirely.
                                            # Copied from the client profile as is; never
                                            # set to false because a Power BI read failed
  "hours_error": false,                     # true -> the Power BI read failed after retries:
                                            # the tiles are replaced by a loud notice telling
                                            # the PM to delete it or re-run before sending.
                                            # With show_hours on, every hours value blank and
                                            # no hours_error fails the build
  "managed_services": false,                # true -> managed services tiles instead:
  "monthly_budget_hours": "30",             #   row 1: Monthly Hours, Used This Month (red
  "month_hours_used": "12.5",               #   when over), Remaining. No rollover.
  "hours_as_of": "October 9, 2026",         #   date the hours were pulled; required
                                            #   whenever month_hours_used is given.
                                            #   row 2: Agreement Hours (est_hours), Used to
                                            #   Date (act_hours, red when over), % of
                                            #   Agreement Used (computed). Dropped when both
                                            #   est_hours and act_hours are blank.
                                            #   Also relabels the header and summary.
  "completion_short": "Sep 30",
  "completion_label": "Est. Go Live",       # 4th tile's caption; defaults to "Est. Go Live"
  "pm": "...", "lead_consultant": "...",
  "account_manager": "...",                 # 3rd People-row name ("sponsor" still accepted)
  "sponsor_label": "Account Manager",       # 3rd People-row caption
  "summary": "one or two sentences",
  "work_completed": ["...", "..."],         # empty/omitted -> section removed
  "next_steps": ["...", "..."],
  "decisions": ["..."],
  "action_items": [{"text": "...", "owner": "Name"}],   # max 3, <=20 words each, owner required
  "action_item_log_url": "https://...",     # optional; "See the full action item log here"
                                            # directly under the action items
  "next_checkpoint": "Weekly status call, Wednesday Sept 2 at 11:00 AM ET",
                                            # renders as one bold line under the
                                            # action items; replaces the old
                                            # Next Steps section
  # "next_steps" is NO LONGER a section. It duplicated the action items one for
  # one, so an older content file's next_steps entries are folded into
  # action_items automatically; one without a named owner fails the build.
  "risks": [{"risk": "...", "mitigation": "..."}],   # or ["plain string", ...]
  "hours_by_task": {                        # optional; omit to hide the section.
     "period": "October 11 - 17, 2026",     #   last completed Sun-Sat week, from PM Reports
     "rows": [{"task": "Data Migration", "hours": "12.5"}],
     "total": "20.75"                       #   optional; computed from rows when omitted
  },                                        #   renders directly above Outstanding Invoices
  "invoices": {                             # optional; omit to hide the section
     "rows": [{"invoice": "...", "date": "...", "days": "30", "amount": "$5,250.00"}],
     "total": "$10,500.00"
  },
  "signature": {"name": "...", "title": "...", "firm": "Eide Bailly",
                "email": "...", "phone": "..."}          # required
}
"""
import sys
import json
import pathlib
import re
from html import escape
from urllib.parse import urlsplit

HERE = pathlib.Path(__file__).resolve().parent
SKILL = HERE.parent
TEMPLATE = SKILL / "templates" / "weekly-status-template.html"

DASH = "&mdash;"
PLACEHOLDER_RE = re.compile(r"\[\[[A-Z_]+\]\]")

DEFAULT_COMPLETION_LABEL = "Est. Go Live"
DEFAULT_SPONSOR_LABEL = "Account Manager"
DEFAULT_FIRM = "Eide Bailly"

# Layout lives in the style attribute, never in an HTML attribute: width=/valign= are
# stripped in transit (see the module docstring), which is what collapsed the bullet
# gutter and let the marker wrap under its own text.
BULLET = ('<tr><td style="width:18px;vertical-align:top;padding:0;font-size:15px;line-height:1.55;'
          'color:#43A862;font-weight:700;">&bull;</td>'
          '<td style="padding:0 0 8px;font-size:15px;line-height:1.55;color:#0E172D;">{txt}</td></tr>')
CHECK = ('<tr><td style="width:22px;vertical-align:top;padding:0;font-size:16px;line-height:1.5;'
         'color:#496180;">&#9744;</td>'
         '<td style="padding:0 0 8px;font-size:15px;line-height:1.5;color:#0E172D;">'
         '{txt} <span style="color:#6C7884;">(Owner: {owner})</span></td></tr>')

# Each optional block spans from its start anchor up to (not including) the next anchor.
SECTION_ANCHORS = {
    "work_completed": ("<!-- ===== SECTION: Work Completed ===== -->", "<!-- ===== SECTION: Decisions ===== -->"),
    "decisions": ("<!-- ===== SECTION: Decisions ===== -->", "<!-- ===== SECTION: Open Action Items ===== -->"),
    "action_items": ("<!-- ===== SECTION: Open Action Items ===== -->", "<!-- ===== RISK / MITIGATION ===== -->"),
    "risks": ("<!-- ===== RISK / MITIGATION ===== -->", "[[INVOICES_BLOCK]]"),
    "_stat_tiles": ("<!-- ===== STAT TILES ===== -->", "<!-- People row -->"),
}

# Managed services tiles. Same markup as the template's tiles, three across.
MS_TILE = ('      <td style="width:{w};vertical-align:top;padding:{pad};">\n'
           '        <table role="presentation" style="width:100%;background-color:{bg};{border}border-collapse:collapse;">\n'
           '          <tbody><tr><td align="center" style="padding:14px 6px;font-family:\'Segoe UI\',Arial,sans-serif;">\n'
           '            <div style="font-size:24px;font-weight:700;color:{num};line-height:1;">{value}</div>\n'
           '            <div style="font-size:10px;font-weight:600;letter-spacing:0.06em;text-transform:uppercase;'
           'color:{cap};padding-top:6px;">{label}</div>\n'
           '          </td></tr>\n'
           '        </tbody></table>\n'
           '      </td>\n')
OVER_BUDGET_RED = "#C0392B"  # the red already used on the invoices "Please note" line

# CSS the mail pipeline discards. Any two of these in one style attribute and the
# sanitizer drops the whole attribute, taking the surviving declarations with it.
BANNED_CSS = ("border-radius", "max-width", "overflow", "mso-", "-webkit-", "-ms-")

# ----------------------------------------------------------------------------
# BREVITY BUDGET (v4)
#
# The layout was always scannable; the CONTENT was not. A real report shipped
# with 21 bullets and a 60-word lead bullet, which no executive reads. These
# caps are enforced as BUILD ERRORS, not warnings: a cap that can be ignored is
# not a cap. When a build fails here the fix is to cut and tighten the copy,
# never to raise the number. Detail that gets cut is not lost - it lives in the
# working email threads, which is where it belongs.
MAX_ITEMS = {
    "work_completed": 3,
    "decisions": 2,
    "action_items": 3,
    "risks": 1,
}
MAX_BULLET_WORDS = 20      # one line, readable at a glance
MAX_SUMMARY_WORDS = 40     # two short sentences
MAX_RISK_WORDS = 30        # risk and mitigation are counted separately

# ----------------------------------------------------------------------------
# PLAIN-LANGUAGE LINT (v4)
#
# The reader is a controller or an owner, not a consultant. Part numbers, lot
# and heat identifiers, internal system object names and to-the-penny figures
# are working-thread detail that makes a status report unreadable. These are
# WARNINGS, not errors: the occasional identifier is legitimate, and a false
# positive must never block a client draft. Read them, then tighten the copy.
JARGON_ALLOW = {
    "BC", "PO", "POS", "AR", "AP", "GL", "ERP", "ACH", "PDF", "ETA", "EB",
    "US", "ID", "IT", "HR", "KPI", "SOW", "UAT", "QA", "CEO", "CFO", "AI",
    "EDI", "API", "CRM", "TBD", "OK", "GB", "MB", "TB", "ET", "CT", "PT", "AM", "PM",
}
# a token mixing letters and digits: 7.625LHCE, B7P, GLH-CUCS-20260131
MIXED_TOKEN_RE = re.compile(r"\b(?=[^\s]*[A-Za-z])(?=[^\s]*\d)[A-Za-z0-9]+(?:[.\-][A-Za-z0-9]+)*\b")
# a shouty acronym that is not on the allow list: CUCS, GLH, MEM
ACRONYM_RE = re.compile(r"\b[A-Z]{2,6}\b")
# money carried to the penny at thousands scale: $212,433.09
PENNY_MONEY_RE = re.compile(r"\$\d{1,3}(?:,\d{3})+\.\d{2}")

# Attributes the mail pipeline strips. <img> is exempt: width/height/border on an
# image survive the trip and are the documented way to size a remote logo.
BANNED_ATTRS = ("width", "height", "bgcolor", "cellpadding", "cellspacing", "valign", "border")
EXEMPT_TAGS = ("img", "meta", "link", "br")
TAG_RE = re.compile(r"<(?!!)([a-zA-Z][a-zA-Z0-9]*)((?:\"[^\"]*\"|'[^']*'|[^>\"'])*)>")
ATTR_RE = re.compile(r"([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))")


def txt(value):
    """Escape a caller-supplied string for use as HTML element text.

    Content originates in meeting transcripts and client email, so it routinely
    contains '<', '>' and '&'. Without this, an angle-bracketed address such as
    '<first.last@example.com>' is parsed as an unknown tag and silently deleted
    from the sent email.
    """
    return escape(str(value), quote=False)


def attr(value):
    """Escape a caller-supplied string for use inside an HTML attribute."""
    return escape(str(value), quote=True)


def check_survivable(html):
    """Fail the build on markup the mail pipeline would rewrite.

    This is the guard rail for the defect v3 exists to fix. The failure it catches
    is invisible at render time - build_report.py writes a perfect-looking file, and
    the layout only falls apart later, inside the recipient's mail client, where no
    one is watching. Catching it here keeps it a build error instead of a client
    seeing an unstyled email.
    """
    problems = []

    for m in TAG_RE.finditer(html):
        tag, attrs = m.group(1).lower(), m.group(2)
        names = {}
        for a in ATTR_RE.finditer(attrs):
            value = a.group(2) or a.group(3) or a.group(4) or ""
            names[a.group(1).lower()] = value

        for prop in BANNED_CSS:
            if prop in names.get("style", "").lower():
                problems.append(
                    "<{}> style carries the banned property {!r}: the mail pipeline "
                    "discards it, and two banned properties in one style attribute "
                    "make it discard the WHOLE attribute - that is what erased the "
                    "600px sheet width.".format(tag, prop))

        if tag in EXEMPT_TAGS:
            continue
        for a in BANNED_ATTRS:
            if a in names:
                problems.append(
                    "<{}> carries the {}= attribute: presentational attributes are "
                    "stripped in transit. Put it in the inline style instead "
                    "(width:600px / width:25% / vertical-align:top / "
                    "border-collapse:collapse).".format(tag, a))
        if tag == "table" and "align" in names:
            problems.append("<table align=...> is stripped in transit; centre the "
                            "sheet with align= on the wrapping <td> instead.")

    if problems:
        sys.exit("ERROR: this template would not survive the mail pipeline:\n  - "
                 + "\n  - ".join(sorted(set(problems))))


def logo_block(logo_url):
    """Build the hero-band brand mark.

    THE REAL IMAGE IS ONLY REACHABLE VIA logo_url (https). Everything else
    falls back to wordmark_block(). Both other routes were tested and BOTH
    are dead ends on this tenant - do not spend time re-deriving them:

      data:  the mail pipeline strips a data: src on the way into the draft,
             leaving a 118x53 empty box. Rejected outright below.
      cid:   survives the pipeline, but nothing can BIND it. The binding call
             is POST /me/messages/{id}/attachments with isInline + contentId.
             Raw Graph POST is refused ("use the dedicated tool"), and the
             dedicated tools (AddDraftAttachments, UploadAttachment) expose
             neither field. Passing the attachment inline to POST /me/messages
             is refused the same way. A cid: src therefore renders as an empty
             box exactly like data: did.

    An https <img> does survive the pipeline intact, width/height attributes and
    all - that was re-confirmed against a live draft when v3 was written. So: set
    logo_url on the profile to an https-hosted PNG and the report carries the real
    mark. Otherwise the wordmark, which is honest, renders everywhere, and needs
    no fetch and no attachment.
    """
    if not logo_url:
        return wordmark_block()
    url = str(logo_url).strip()
    if url.lower().startswith("data:"):
        sys.exit(
            "ERROR: logo_url is a data: URI. The mail pipeline strips data: image "
            "sources, so the logo would render as an empty box. Use an https URL, "
            "or omit logo_url for the wordmark."
        )
    if url.lower().startswith("cid:"):
        sys.exit(
            "ERROR: logo_url is a cid: reference. Nothing available can bind an "
            "inline attachment (isInline/contentId), so it would render as an "
            "empty box. Use an https URL, or omit logo_url for the wordmark."
        )
    if not url.lower().startswith("https://"):
        sys.exit("ERROR: logo_url must be an https:// URL (got {!r}).".format(url))
    return (
        '<img src="{src}" width="118" height="53" alt="Eide Bailly" '
        'style="display:block;border:0;width:118px;height:53px;'
        "font-family:'Segoe UI',Arial,sans-serif;font-size:21px;font-weight:600;"
        'color:#FFFFFF;">'.format(src=attr(url))
    )


def wordmark_block():
    """Live-text brand mark - the default, because no attachment route works.

    Two things this gets right that a naive text swap does not:

    1. It occupies the SAME 53px the logo image did, so the navy hero band
       keeps its height and the "Weekly Status" tag opposite stays optically
       balanced. A bare text node collapses the band by ~19px and makes the
       header look squat.
    2. It carries NO rule of its own. The template already draws a full-width
       #6EDC82 divider at the foot of the hero band; a second short rule up
       here reads as a stray underline rather than a brand element.

    Letter-spacing is tightened slightly and the weight raised to 700 so the
    type reads as a mark rather than as a stray line of body copy.
    """
    return (
        '<table role="presentation" style="border-collapse:collapse;"><tbody>'
        '<tr><td style="height:53px;vertical-align:middle;padding:0;'
        'font-family:\'Segoe UI\',\'Segoe UI Semibold\',Arial,sans-serif;'
        'font-size:26px;line-height:53px;font-weight:700;letter-spacing:-0.01em;'
        'color:#FFFFFF;white-space:nowrap;">'
        'Eide&nbsp;Bailly</td></tr>'
        '</tbody></table>'
    )


def bullets(items):
    return "".join(BULLET.format(txt=txt(x)) for x in items)


def checks(items):
    return "".join(
        CHECK.format(txt=txt(i["text"]), owner=txt(i.get("owner") or "TBD"))
        for i in items
    )


def risks_html(items):
    parts = []
    for r in items:
        if isinstance(r, str):
            parts.append(txt(r))
        else:
            s = "<strong>{}</strong>".format(txt(r["risk"]))
            if r.get("mitigation"):
                s += ' <span style="color:#4A555F;">Mitigation: {}</span>'.format(txt(r["mitigation"]))
            parts.append(s)
    return "<br><br>".join(parts)


def signature_html(sig):
    sig = sig or {}
    out = ['<div style="font-weight:700;color:#0E172D;">{}</div>'.format(txt(sig.get("name", "")))]
    if sig.get("title"):
        out.append('<div style="color:#4A555F;font-size:14px;">{}</div>'.format(txt(sig["title"])))
    # Firm line carries no legal suffix: a status email is body copy, not a
    # signatory document. "Eide Bailly Advisory LLC" belongs only on SOWs,
    # sign-offs and invoices; "Eide Bailly LLP" is audit & attest only.
    out.append('<div style="color:#4A555F;font-size:14px;">{}</div>'.format(txt(sig.get("firm") or DEFAULT_FIRM)))
    contact = []
    if sig.get("email"):
        contact.append('<a href="mailto:{href}" style="color:#43A862;text-decoration:none;">{shown}</a>'.format(
            href=attr(sig["email"]), shown=txt(sig["email"])))
    if sig.get("phone"):
        sep = ' <span style="color:#C4CDD6;">&middot;</span> ' if contact else ''
        contact.append(sep + '<span style="color:#4A555F;">{}</span>'.format(txt(sig["phone"])))
    if contact:
        out.append('<div style="font-size:14px;padding-top:2px;">{}</div>'.format("".join(contact)))
    return "\n        ".join(out)


def _fmt_hours(v):
    """Hours always read as 0.00 so the column lines up."""
    try:
        return "{:,.2f}".format(float(str(v).replace(",", "")))
    except (TypeError, ValueError):
        sys.exit("ERROR: hours_by_task hours must be numeric, got {!r}".format(v))


def hours_by_task_html(hbt):
    """Hours by Task: one row per project task for the reporting week, plus a total.
    Billable hours only, read from PM Reports. Never invented: omit the block when
    the read fails. Styled to match the Outstanding Invoices table."""
    if not hbt or not hbt.get("rows"):
        return ""
    rows = list(hbt["rows"])
    for r in rows:
        if not str(r.get("task", "")).strip():
            sys.exit("ERROR: every hours_by_task row needs a task name.")
        _fmt_hours(r.get("hours"))
    total = hbt.get("total")
    if total in (None, ""):
        total = sum(float(str(r["hours"]).replace(",", "")) for r in rows)
    b = "border-bottom:1px solid #EEF1F4;"
    body = []
    for r in rows:
        body.append(
            '<tr>'
            '<td style="padding:10px 12px;font-size:14px;color:#0E172D;{b}">{task}</td>'
            '<td align="right" style="padding:10px 12px;font-size:14px;color:#0E172D;font-weight:700;{b}">{hours}</td>'
            '</tr>'.format(b=b, task=txt(r["task"]), hours=_fmt_hours(r["hours"])))
    body.append(
        '<tr><td style="background-color:#F6F6F6;padding:10px 12px;font-size:13px;'
        'font-weight:700;color:#0E172D;border-top:1px solid #E4E7EC;">Total Hours</td>'
        '<td align="right" style="background-color:#F6F6F6;padding:10px 12px;font-size:14px;'
        'font-weight:700;color:#0E172D;border-top:1px solid #E4E7EC;">{}</td></tr>'.format(_fmt_hours(total)))
    period = hbt.get("period")
    if period:
        intro = ('    <p style="margin:12px 0 16px;font-family:Calibri,\'Segoe UI\',Arial,sans-serif;font-size:13px;'
                 'line-height:1.55;color:#4A555F;">Billable hours by project task for {}.</p>\n'.format(txt(period)))
    else:
        intro = '    <div style="height:14px;line-height:14px;font-size:0;">&nbsp;</div>\n'
    return (
        '  <!-- ===== HOURS BY TASK ===== -->\n'
        '  <tr>\n  <td style="padding:26px 36px 0;">\n'
        '    <table role="presentation" style="border-collapse:collapse;"><tbody><tr><td '
        'style="padding:0;font-family:\'Segoe UI\',Arial,sans-serif;font-size:12px;font-weight:600;letter-spacing:0.1em;'
        'text-transform:uppercase;color:#0E172D;">Hours by Task</td></tr>\n'
        '    <tr><td style="padding:7px 0 0;"><div style="width:40px;height:3px;background-color:#6EDC82;'
        'font-size:0;line-height:0;">&nbsp;</div></td></tr></tbody></table>\n'
        + intro +
        '    <table role="presentation" style="width:100%;border:1px solid #E4E7EC;border-collapse:collapse;'
        'font-family:Calibri,\'Segoe UI\',Arial,sans-serif;">\n'
        '      <tbody><tr>\n'
        '        <td style="background-color:#0E172D;padding:9px 12px;font-size:11px;font-weight:600;'
        'letter-spacing:0.04em;text-transform:uppercase;color:#FFFFFF;">Project Task</td>\n'
        '        <td align="right" style="background-color:#0E172D;padding:9px 12px;font-size:11px;'
        'font-weight:600;letter-spacing:0.04em;text-transform:uppercase;color:#FFFFFF;">Hours</td>\n'
        '      </tr>\n      ' + "\n      ".join(body) + '\n      </tbody>\n    </table>\n  </td>\n  </tr>\n\n  ')


PROJECT_INVOICE_NOTE = ("all due payments must be current in order to complete the Go-Live phase "
                        "of Eide Bailly projects.")
# Managed services has no go-live. Wording follows the payment terms in the firm's
# managed services agreement (Net 30; good standing means nothing over 30 days past due).
MANAGED_INVOICE_NOTE = ("to keep managed services in good standing, invoices must not be more "
                        "than 30 days past due.")


def invoices_html(inv, managed=False):
    if not inv or not inv.get("rows"):
        return ""
    rows = list(inv["rows"])
    body = []
    for idx, r in enumerate(rows):
        last = (idx == len(rows) - 1) and not inv.get("total")
        b = "" if last else "border-bottom:1px solid #EEF1F4;"
        body.append(
            '<tr>'
            '<td style="padding:10px 12px;font-size:14px;color:#0E172D;{b}">{invoice}</td>'
            '<td style="padding:10px 12px;font-size:14px;color:#4A555F;{b}">{date}</td>'
            '<td align="center" style="padding:10px 12px;font-size:14px;color:#4A555F;{b}">{days}</td>'
            '<td align="right" style="padding:10px 12px;font-size:14px;color:#0E172D;font-weight:700;{b}">{amount}</td>'
            '</tr>'.format(b=b, invoice=txt(r["invoice"]), date=txt(r["date"]),
                           days=txt(r["days"]), amount=txt(r["amount"])))
    if inv.get("total"):
        body.append(
            '<tr><td colspan="3" style="background-color:#F6F6F6;padding:10px 12px;font-size:13px;'
            'font-weight:700;color:#0E172D;border-top:1px solid #E4E7EC;">Total Due</td>'
            '<td align="right" style="background-color:#F6F6F6;padding:10px 12px;font-size:14px;'
            'font-weight:700;color:#0E172D;border-top:1px solid #E4E7EC;">{}</td></tr>'.format(txt(inv["total"])))
    return (
        '  <tr>\n  <td style="padding:26px 36px 0;">\n'
        '    <table role="presentation" style="border-collapse:collapse;"><tbody><tr><td '
        'style="padding:0;font-family:\'Segoe UI\',Arial,sans-serif;font-size:12px;font-weight:600;letter-spacing:0.1em;'
        'text-transform:uppercase;color:#0E172D;">Outstanding Invoices</td></tr>\n'
        '    <tr><td style="padding:7px 0 0;"><div style="width:40px;height:3px;background-color:#6EDC82;'
        'font-size:0;line-height:0;">&nbsp;</div></td></tr></tbody></table>\n'
        '    <p style="margin:12px 0 0;font-family:Calibri,\'Segoe UI\',Arial,sans-serif;font-size:13px;'
        'line-height:1.55;color:#C0392B;"><strong>Please note:</strong> '
        + (MANAGED_INVOICE_NOTE if managed else PROJECT_INVOICE_NOTE) + '</p>\n'
        '    <p style="margin:10px 0 16px;font-family:Calibri,\'Segoe UI\',Arial,sans-serif;font-size:13px;'
        'line-height:1.55;color:#4A555F;">The table below lists open invoices for '
        'this project. Invoices 30 days past due accrue a 1.0% late fee. For a statement or copies, contact '
        '<a href="mailto:admintechconsulting@eidebailly.com" style="color:#43A862;text-decoration:underline;">'
        'admintechconsulting@eidebailly.com</a>. Pay via ACH/check or use Online Bill Pay at '
        '<a href="http://www.eidebailly.com/PayBill" style="color:#43A862;text-decoration:underline;">'
        'eidebailly.com/PayBill</a>.</p>\n'
        '    <table role="presentation" style="width:100%;border:1px solid #E4E7EC;border-collapse:collapse;'
        'font-family:Calibri,\'Segoe UI\',Arial,sans-serif;">\n'
        '      <tbody><tr>\n'
        '        <td style="background-color:#0E172D;padding:9px 12px;font-size:11px;font-weight:600;'
        'letter-spacing:0.04em;text-transform:uppercase;color:#FFFFFF;">Invoice</td>\n'
        '        <td style="background-color:#0E172D;padding:9px 12px;font-size:11px;font-weight:600;'
        'letter-spacing:0.04em;text-transform:uppercase;color:#FFFFFF;">Date</td>\n'
        '        <td align="center" style="background-color:#0E172D;padding:9px 12px;font-size:11px;'
        'font-weight:600;letter-spacing:0.04em;text-transform:uppercase;color:#FFFFFF;">Days Open</td>\n'
        '        <td align="right" style="background-color:#0E172D;padding:9px 12px;font-size:11px;'
        'font-weight:600;letter-spacing:0.04em;text-transform:uppercase;color:#FFFFFF;">Amount Due</td>\n'
        '      </tr>\n      ' + "\n      ".join(body) + '\n      </tbody>\n    </table>\n  </td>\n  </tr>')


MANAGED_LABELS = (
    ('color:#8ADC9A;">Project Status Update</div>', 'color:#8ADC9A;">Managed Services Update</div>'),
    ('color:#43A862;">Project Summary</div>', 'color:#43A862;">Current Status</div>'),
)


def apply_managed_labels(html):
    """Managed services is ongoing work, not a project with a finish line, so the
    header eyebrow and the summary heading say so."""
    for old, new in MANAGED_LABELS:
        if old not in html:
            sys.exit("ERROR: template label not found: {!r}. The template and this "
                     "renderer are out of sync.".format(old))
        html = html.replace(old, new, 1)
    return html


def drop_between(html, start, end):
    """Remove html[start:end). Both anchors are template constants, so a miss means
    the template was edited incompatibly - fail loudly instead of silently leaving
    an empty section heading in a client-facing email."""
    i = html.find(start)
    j = html.find(end)
    if i == -1 or j == -1:
        missing = start if i == -1 else end
        sys.exit("ERROR: template anchor not found: {!r}. The template and this "
                 "renderer are out of sync.".format(missing))
    if j <= i:
        sys.exit("ERROR: template anchors out of order: {!r} does not precede {!r}.".format(start, end))
    return html[:i] + html[j:]


def normalize_pct(value):
    """The "% of Estimate" tile reads as a percentage, so "74" and "74%" must both
    render as "74%". Accept either form, always emit "NN%"."""
    s = str(value).strip()
    if not s:
        return ""
    if s.endswith("%"):
        return s
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return s + "%"
    return s


def hours_number(label, value):
    s = str(value).strip().replace(",", "")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        sys.exit("ERROR: {} must be a number of hours (got {!r}).".format(label, value))
    return float(s)


def fmt_hours(n):
    return "{:.2f}".format(n).rstrip("0").rstrip(".")


MS_GREY = dict(bg="#F6F6F6", border="border:1px solid #E4E7EC;", num="#0E172D", cap="#6C7884")
MS_NAVY = dict(bg="#0E172D", border="", num="#6EDC82", cap="#AAB6C6")


def ms_tile_row(first, second, third):
    """One row of three tiles; each argument is (value, label, colours)."""
    tiles = "".join(
        MS_TILE.format(w=w, pad=pad, value=value, label=label, **colours)
        for (value, label, colours), (w, pad) in zip(
            (first, second, third), (("33%", "0 5px 0 0"), ("34%", "0 5px"), ("33%", "0 0 0 5px"))))
    return ('    <table role="presentation" style="width:100%;border-collapse:collapse;">\n'
            '    <tbody><tr>\n' + tiles + '    </tr>\n    </tbody></table>')


def agreement_row_html(content):
    """Agreement to date: the managed services project's Estimated Hours (the agreement
    total) and Actual Hours (used since the agreement started), from PM Reports. Dropped
    when neither was supplied, so profiles without an agreement total read as before."""
    total_raw = str(content.get("est_hours") or "").strip()
    used_raw = str(content.get("act_hours") or "").strip()
    if not total_raw and not used_raw:
        return ""
    total = hours_number("est_hours", total_raw) if total_raw else None
    used = hours_number("act_hours", used_raw) if used_raw else None
    both = total is not None and used is not None
    pct = "{:.0f}%".format(used / total * 100) if both and total > 0 else ""
    over = both and used > total
    return '\n    <div style="height:10px;line-height:10px;font-size:0;">&nbsp;</div>\n' + ms_tile_row(
        (txt(fmt_hours(total)) if total is not None else DASH, "Agreement Hours", MS_GREY),
        (txt(fmt_hours(used)) if used is not None else DASH, "Used to Date",
         dict(MS_GREY, num=OVER_BUDGET_RED if over else "#0E172D")),
        (txt(pct) or DASH, "% of Agreement Used", MS_NAVY))


def managed_tiles_html(content):
    """Managed services stat tiles. Row one is the current calendar month against a
    fixed monthly allocation; the firm's rollover policy is deliberately ignored.
    Row two, when supplied, is the agreement to date."""
    budget_raw = str(content.get("monthly_budget_hours") or "").strip()
    used_raw = str(content.get("month_hours_used") or "").strip()
    budget = hours_number("monthly_budget_hours", budget_raw) if budget_raw else None
    used = hours_number("month_hours_used", used_raw) if used_raw else None
    as_of = str(content.get("hours_as_of") or "").strip()
    if used is not None and not as_of:
        sys.exit("ERROR: month_hours_used needs hours_as_of, the date the hours were "
                 "pulled. Time entered late is not counted yet, so the date must show.")

    over = budget is not None and used is not None and used > budget
    remaining = fmt_hours(max(budget - used, 0)) if budget is not None and used is not None else ""
    month_row = ms_tile_row(
        (txt(fmt_hours(budget)) if budget is not None else DASH, "Monthly Hours", MS_GREY),
        (txt(fmt_hours(used)) if used is not None else DASH, "Used This Month",
         dict(MS_GREY, num=OVER_BUDGET_RED if over else "#0E172D")),
        (txt(remaining) or DASH, "Remaining", MS_NAVY))
    as_of_line = ""
    if as_of:
        as_of_line = ('\n    <div style="padding-top:8px;font-family:Calibri,\'Segoe UI\',Arial,sans-serif;'
                      'font-size:12px;color:#6C7884;">Hours as of {}</div>'.format(txt(as_of)))
    return (
        SECTION_ANCHORS["_stat_tiles"][0] + '\n  <tr>\n  <td style="padding:24px 36px 6px;">\n'
        + month_row + agreement_row_html(content) + as_of_line
        + '\n  </td>\n  </tr>\n\n  '
    )


def word_count(value):
    return len(str(value).split())


def fold_next_steps(content):
    """Merge a legacy "next_steps" list into "action_items".

    Next Steps and Open Action Items were two sections holding one idea. A real
    report listed "void the checks", "re-import them", "record the process
    videos" and "provide the per-unit costs" in BOTH - the duplication was
    structural, not an authoring slip, so the template now carries a single
    owned list and this folds any older content forward rather than breaking it.

    Accepts plain strings or {"text": ..., "owner": ...}. A bare string has no
    stated owner, so it becomes "TBD" and enforce_brevity then rejects it: an
    item nobody committed to by name does not belong in a client report.
    """
    steps = content.pop("next_steps", None)
    if not steps:
        return
    merged = list(content.get("action_items") or [])
    for s in steps:
        merged.append(s if isinstance(s, dict) else {"text": s, "owner": "TBD"})
    content["action_items"] = merged
    print('NOTE: "next_steps" was folded into "action_items" - the template now '
          "carries one owned list. Put next steps there directly.")


def enforce_brevity(content):
    """Fail the build when the report is too long or too dense to be read.

    Deliberately an error. The whole failure mode this guards against is a
    report that is individually defensible line by line and unreadable as a
    whole, which no warning ever stops.
    """
    problems = []

    for key, cap in MAX_ITEMS.items():
        items = content.get(key) or []
        if len(items) > cap:
            problems.append(
                "{} has {} entries; the cap is {}. Cut or merge - do not raise "
                "the cap.".format(key, len(items), cap))

    def too_long(label, value, cap):
        n = word_count(value)
        if n > cap:
            problems.append(
                '{} runs {} words; the cap is {}. Lead with the outcome and '
                'drop the mechanism: "{}"'.format(
                    label, n, cap, " ".join(str(value).split()[:8]) + "..."))

    if content.get("summary"):
        too_long("summary", content["summary"], MAX_SUMMARY_WORDS)

    for key in ("work_completed", "decisions"):
        for i, b in enumerate(content.get(key) or [], 1):
            too_long("{}[{}]".format(key, i), b, MAX_BULLET_WORDS)

    for i, a in enumerate(content.get("action_items") or [], 1):
        too_long("action_items[{}]".format(i), a.get("text", ""), MAX_BULLET_WORDS)
        owner = str(a.get("owner") or "").strip()
        if not owner or owner.upper() == "TBD":
            problems.append(
                'action_items[{}] has no named owner. If nobody committed to it '
                'by name, drop it: "{}"'.format(
                    i, " ".join(str(a.get("text", "")).split()[:8]) + "..."))

    for i, r in enumerate(content.get("risks") or [], 1):
        if isinstance(r, str):
            too_long("risks[{}]".format(i), r, MAX_RISK_WORDS)
        else:
            too_long("risks[{}].risk".format(i), r.get("risk", ""), MAX_RISK_WORDS)
            if r.get("mitigation"):
                too_long("risks[{}].mitigation".format(i), r["mitigation"], MAX_RISK_WORDS)

    if content.get("next_checkpoint"):
        too_long("next_checkpoint", content["next_checkpoint"], MAX_BULLET_WORDS)

    if problems:
        sys.exit("ERROR: this report is not ready to send:\n  - "
                 + "\n  - ".join(problems))


FIRST_SECOND_PERSON = {
    "we", "our", "ours", "ourselves", "us", "you", "your", "yours", "yourself",
    "yourselves", "me", "my", "myself",
}
# "Phase I" is a roman numeral, not the pronoun.
ROMAN_NUMERAL_LEAD = {"phase", "part", "step", "stage", "tier", "level", "wave", "group",
                      "type", "class", "module", "section", "sprint", "release"}


def person_words(text):
    """First and second person words in a string, in order of appearance."""
    found = []
    words = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", str(text))
    for i, w in enumerate(words):
        base = w.split("'")[0]
        if len(base) > 1 and base.isupper():  # US, ME
            continue
        if base.lower() in FIRST_SECOND_PERSON:
            found.append(w)
        elif base == "I" and not (i and words[i - 1].lower() in ROMAN_NUMERAL_LEAD):
            found.append(w)
    return found


def enforce_voice(content):
    """Fail the build when the copy speaks as "we" or to "you".

    The report is written in the third person. An error, not a warning, because
    the drafting model drifts back to "we" and a warning is never read.
    """
    fields = []
    if content.get("summary"):
        fields.append(("summary", content["summary"]))
    for key in ("work_completed", "decisions"):
        for i, b in enumerate(content.get(key) or [], 1):
            fields.append(("{}[{}]".format(key, i), b))
    for i, a in enumerate(content.get("action_items") or [], 1):
        fields.append(("action_items[{}]".format(i), a.get("text", "")))
    for i, r in enumerate(content.get("risks") or [], 1):
        if isinstance(r, str):
            fields.append(("risks[{}]".format(i), r))
        else:
            fields.append(("risks[{}].risk".format(i), r.get("risk", "")))
            fields.append(("risks[{}].mitigation".format(i), r.get("mitigation", "")))
    if content.get("next_checkpoint"):
        fields.append(("next_checkpoint", content["next_checkpoint"]))

    problems = []
    for label, value in fields:
        words = person_words(value)
        if words:
            problems.append('{} uses "{}": "{}"'.format(
                label, ", ".join(sorted(set(words), key=str.lower)),
                " ".join(str(value).split()[:8]) + "..."))
    if problems:
        sys.exit("ERROR: write in the third person. Name the people or the team, "
                 "or use the passive (\"A production order demonstration was "
                 "completed.\"). Never \"we\" or \"you\":\n  - "
                 + "\n  - ".join(problems))


def plain_language_warnings(content):
    """Warn on copy the client will not parse. Never blocks the build.

    Scans body copy only. The invoice table is exempt by design: an invoice
    number IS an identifier and a payable amount SHOULD carry its cents.
    """
    notes = []

    def scan(label, value):
        s = str(value)
        for token in sorted(set(MIXED_TOKEN_RE.findall(s))):
            if token.upper() in JARGON_ALLOW or re.fullmatch(r"\d+[a-z]{2}", token):
                continue
            notes.append('{}: "{}" reads as a part/lot identifier. Describe it '
                         "in words instead.".format(label, token))
        for token in sorted(set(ACRONYM_RE.findall(s))):
            if token in JARGON_ALLOW:
                continue
            notes.append('{}: "{}" is an internal name the client may not know. '
                         "Spell it out or drop it.".format(label, token))
        for amount in sorted(set(PENNY_MONEY_RE.findall(s))):
            notes.append('{}: "{}" is precise to the penny. Round it '
                         "(about $212K reads better than $212,433.09).".format(label, amount))

    if content.get("summary"):
        scan("summary", content["summary"])
    for key in ("work_completed", "decisions"):
        for i, b in enumerate(content.get(key) or [], 1):
            scan("{}[{}]".format(key, i), b)
    for i, a in enumerate(content.get("action_items") or [], 1):
        scan("action_items[{}]".format(i), a.get("text", ""))
    for i, r in enumerate(content.get("risks") or [], 1):
        scan("risks[{}]".format(i), r if isinstance(r, str) else
             " ".join(filter(None, [r.get("risk"), r.get("mitigation")])))

    for n in notes:
        print("STYLE: " + n)


def next_checkpoint_html(value):
    """The one line that survived the Next Steps section."""
    if not value:
        return ""
    return ('\n    <p style="margin:14px 0 0;font-family:Calibri,\'Segoe UI\',Arial,sans-serif;'
            'font-size:15px;line-height:1.5;color:#0E172D;">'
            '<strong>Next checkpoint:</strong> {}</p>'.format(txt(value)))


def action_item_log_link_html(value):
    """Render the optional external action-item log link, under the action items."""
    if not value:
        return ""
    url = str(value).strip()
    parsed = urlsplit(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
        sys.exit("ERROR: action_item_log_url must be an HTTPS URL with a host.")
    return (
        '\n    <p style="margin:6px 0 0;font-family:Calibri,\'Segoe UI\',Arial,sans-serif;'
        'font-size:14px;line-height:1.5;color:#0E172D;">'
        '<a href="{url}" style="color:#267A45;text-decoration:underline;">'
        'See the full action item log here</a></p>'.format(url=attr(url))
    )


def has_text(value):
    return bool(str(value or "").strip())


def enforce_hours_present(content):
    """Fail the build when the tiles are on but no hours were supplied.

    Every hours value blank is the signature of a failed Power BI read. Without
    this check the report quietly ships a row of dashes, or the drafting model
    "fixes" it by switching the tiles off. Either the read succeeds, or the draft
    says out loud that it did not (hours_error).
    """
    if content.get("show_hours") is False or content.get("hours_error") is True:
        return
    if content.get("managed_services") is True:
        keys = ("month_hours_used",)
    else:
        keys = ("est_hours", "act_hours", "pct_estimate", "completion_short")
    if not any(has_text(content.get(k)) for k in keys):
        sys.exit(
            "ERROR: the hours tiles are on for this client, but no hours were supplied "
            "({}). A blank result is a failed Power BI read, not a reason to drop the "
            "tiles: retry the PM Reports read. If it still fails, set \"hours_error\": true "
            "so the draft carries the connection-error notice. Never set show_hours to "
            "false, here or on the client profile, because a read failed.".format(", ".join(keys)))


def hours_error_html():
    """Stands in for the stat tiles when Power BI could not be read. Loud on purpose:
    it is an instruction to the PM, and must not reach the client."""
    return (
        SECTION_ANCHORS["_stat_tiles"][0] + '\n  <tr>\n  <td style="padding:24px 36px 6px;">\n'
        '    <table role="presentation" style="width:100%;background-color:#FFF4E0;'
        'border:2px solid #E6A23C;border-collapse:collapse;">\n'
        '      <tbody><tr><td style="padding:14px 16px;font-family:Calibri,\'Segoe UI\',Arial,sans-serif;'
        'font-size:14px;line-height:1.5;color:#0E172D;">\n'
        '        <div style="font-family:\'Segoe UI\',Arial,sans-serif;font-size:12px;font-weight:700;'
        'letter-spacing:0.06em;text-transform:uppercase;color:#9A5B00;">'
        'Remove before sending: Power BI connection error</div>\n'
        '        <div style="padding-top:6px;">The Power BI connection encountered an error, so the '
        'project hours could not be loaded. Before sending, either delete this notice and send the '
        'report without hours, or run the report again in Cowork. Trying again usually fixes it.</div>\n'
        '      </td></tr>\n'
        '      </tbody></table>\n'
        '  </td>\n  </tr>\n\n  '
    )


def main():
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2 or flags - {"--wordmark"}:
        sys.exit("Usage: python scripts/build_report.py <content.json> <output.html> [--wordmark]")
    content = json.loads(pathlib.Path(args[0]).read_text(encoding="utf-8"))

    fold_next_steps(content)
    enforce_brevity(content)
    enforce_voice(content)
    enforce_hours_present(content)
    plain_language_warnings(content)

    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.split("</html>", 1)[0] + "</html>"  # drop trailing maintainer note
    managed = content.get("managed_services") is True
    if managed:
        html = apply_managed_labels(html)

    # --wordmark forces the text mark even when logo_url is set (useful to
    # preview what a recipient blocking remote images will see).
    logo = wordmark_block() if "--wordmark" in flags else logo_block(content.get("logo_url"))
    pct = normalize_pct(content.get("pct_estimate", ""))

    # remove optional sections with no content
    for key in ["work_completed", "decisions", "action_items", "risks"]:
        # the checkpoint line and the log link live inside the action-items block, so
        # that block survives an empty list whenever either still needs somewhere to sit
        if key == "action_items" and (content.get("next_checkpoint") or content.get("action_item_log_url")):
            continue
        if not content.get(key):
            html = drop_between(html, *SECTION_ANCHORS[key])
    if content.get("show_hours") is False:
        html = drop_between(html, *SECTION_ANCHORS["_stat_tiles"])
    elif content.get("hours_error") is True:
        at = html.find(SECTION_ANCHORS["_stat_tiles"][0])
        html = drop_between(html, *SECTION_ANCHORS["_stat_tiles"])
        html = html[:at] + hours_error_html() + html[at:]
    elif managed:
        at = html.find(SECTION_ANCHORS["_stat_tiles"][0])
        html = drop_between(html, *SECTION_ANCHORS["_stat_tiles"])
        html = html[:at] + managed_tiles_html(content) + html[at:]

    sig = content.get("signature") or {}

    # Plain-text values are escaped, then fall back to the dash glyph when blank.
    # An empty string counts as blank: an absent value and an explicit "" should
    # both show the placeholder, not an empty tile.
    repl = {
        "[[LOGO_BLOCK]]": logo,
        "[[CLIENT]]": txt(content.get("client", "")),
        "[[REPORT_DATE]]": txt(content.get("report_date", "")),
        "[[EST_HOURS]]": txt(content.get("est_hours") or "") or DASH,
        "[[ACT_HOURS]]": txt(content.get("act_hours") or "") or DASH,
        "[[PCT_ESTIMATE]]": txt(pct) or DASH,
        "[[COMPLETION_SHORT]]": txt(content.get("completion_short") or "") or DASH,
        "[[COMPLETION_LABEL]]": txt(content.get("completion_label") or DEFAULT_COMPLETION_LABEL),
        "[[PM]]": txt(content.get("pm", "")),
        "[[LEAD_CONSULTANT]]": txt(content.get("lead_consultant", "")),
        # "sponsor" is the legacy key; profiles written before the People row was
        # relabelled still use it, so both are accepted.
        "[[SPONSOR]]": txt(content.get("account_manager") or content.get("sponsor") or ""),
        "[[SPONSOR_LABEL]]": txt(content.get("sponsor_label") or DEFAULT_SPONSOR_LABEL),
        "[[SUMMARY]]": txt(content.get("summary", "")),
        "[[ACTION_ITEM_LOG_LINK]]": action_item_log_link_html(content.get("action_item_log_url")),
        "[[FOOTER_FIRM]]": txt(sig.get("firm") or DEFAULT_FIRM),
        # these are already-assembled HTML fragments, not raw text
        "[[WORK_COMPLETED]]": bullets(content.get("work_completed", [])),
        "[[DECISIONS]]": bullets(content.get("decisions", [])),
        "[[ACTION_ITEMS]]": checks(content.get("action_items", [])),
        "[[NEXT_CHECKPOINT]]": next_checkpoint_html(content.get("next_checkpoint")),
        "[[RISKS]]": risks_html(content.get("risks", [])),
        # Hours by Task sits directly above Outstanding Invoices, so it rides the
        # same slot: no template change, and either block can appear on its own.
        "[[INVOICES_BLOCK]]": (hours_by_task_html(content.get("hours_by_task"))
                               + invoices_html(content.get("invoices"), managed)),
        "[[SIGNATURE]]": signature_html(sig),
    }
    for key, value in repl.items():
        html = html.replace(key, value)

    # Catch ANY remaining [[TOKEN]], including one added to the template but never
    # wired into repl. The previous check only re-tested repl's own keys, so it
    # could never fail, and a new template placeholder shipped to the client as
    # literal text.
    left = sorted(set(PLACEHOLDER_RE.findall(html)))
    if left:
        sys.exit("ERROR: unfilled placeholders remain: " + ", ".join(left))

    check_survivable(html)

    pathlib.Path(args[1]).write_text(html, encoding="utf-8")
    print("wrote", args[1], "(" + str(len(html)) + " bytes)")
    if content.get("hours_error") is True and content.get("show_hours") is not False:
        print("WARNING: hours could not be read, so the draft carries the Power BI "
              "connection-error notice. Tell the user it must be deleted, or the report "
              "re-run, before sending.")
    if "<img" not in html:
        print("NOTE: rendered with the text wordmark. Set logo_url (https) on the "
              "profile to carry the real logo image.")


if __name__ == "__main__":
    main()
