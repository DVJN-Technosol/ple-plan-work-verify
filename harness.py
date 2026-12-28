# Copyright 2026 PLE harness authors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).
#
# Portions derived from the PLE Competition Kit sample harnesses
# (sample_submissions/minimal and sample_submissions/plan-verify),
# Copyright 2026 Google LLC, Apache License 2.0. The loop machinery
# (clip/marked/recover/shorten/agent) follows those samples closely; the
# additions here are: (1) hard-constraint-focused planner/worker/verifier
# prompts tuned to PLE's scoring gate, and (2) task-MCP tool integration so the
# agent can drive the task's document/spreadsheet/email/CAD apps, not only bash.

"""Plan -> work -> verify -> fix harness, tuned to PLE's hard-constraint gate.

Why this shape. PLE scores most deliverables as `s = 0.4*p + 0.6*G*O'`, where
`G` is 1 only if EVERY hard (safety/feasibility) constraint holds and 0
otherwise -- so a single unmet hard constraint caps an item at 0.4 regardless of
everything else. The highest-leverage thing a harness can do is therefore to
(a) surface the hard constraints up front, and (b) refuse to finish until each
one has been re-derived in code and shown to hold. That is what the planner,
worker, and verifier roles below are built around.

Roles (each a fresh conversation):
  1. planner  - read-only; inventories deliverables (exact path + format) and
     extracts the HARD constraints with a concrete check for each.
  2. worker   - full tools incl. task MCP; executes, computing with code, and
     self-checks every hard constraint before answering. Its answer is the
     final message.
  3. verifier - read-only (+ read-only MCP); re-derives the hard constraints and
     the key numbers, and fails the deliverable if any hard constraint is unmet
     or merely unverified. Gaps go back to the worker for up to MAX_FIX_ROUNDS.
"""

import asyncio
import json
import os
import re

import openai
import taskbridge

MODEL = os.environ["MODEL_NAME"]
# The model's highest reasoning level: max for Claude, GLM, GPT-6 and
# DeepSeek-V4, high for the others (Gemini refuses max). REASONING_EFFORT
# overrides it.
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
EFFORT = os.environ.get("REASONING_EFFORT") or (
    "max" if any(m in MODEL.lower() for m in MAX_EFFORT_MODELS) else "high"
)
# a fix round wraps up this long before the time limit, and a wrap-up call may
# take as long
WRAP_UP_SEC = 240
WRAP_UP = {
    "role": "user",
    "content": "Time is up for this step. Stop and reply with your answer.",
}
RESULT_CHARS = 20_000  # a longer tool result loses its middle
# Seconds between retries once the SDK's own quick retries are exhausted.
RETRY_WAITS = (5, 15, 30, 60, 120)
# How endpoints word a 400 saying the conversation no longer fits the context
# window: Claude, OpenAI and vLLM, Gemini, xAI.
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
CUT_KEEP = 1000  # characters a tool result keeps once the context is full

# Proactive context control: keep only the newest LIVE_TOOL_RESULTS tool results
# in full and stub older ones. The assistant tool_call just above each stub still
# shows what was read/run, so the model can re-read a file or re-run a tool on
# demand. Compaction runs in batches (COMPACT_SLACK hysteresis) so the cached
# prompt prefix stays stable between compactions instead of busting every step.
LIVE_TOOL_RESULTS = int(os.environ.get("LIVE_TOOL_RESULTS", "40"))
COMPACT_SLACK = int(os.environ.get("COMPACT_SLACK", "24"))
EVICTED_STUB = (
    "\n[earlier output evicted to save context; re-read the file or re-run the"
    " tool above if you need it]"
)
# times in a row an empty or cut-off reply gets a "continue" before the run
# stops
MAX_NUDGES = 3
# lower it for a small context window
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
# Hard per-task dollar cap (0 = disabled). Prices are USD per 1M tokens.
COST_CEIL = float(os.environ.get("COST_CEIL_USD", "0") or 0)
PRICE_IN = float(os.environ.get("PRICE_IN_PM", "0") or 0)
PRICE_CACHE = float(os.environ.get("PRICE_CACHE_PM", "0") or 0)
PRICE_OUT = float(os.environ.get("PRICE_OUT_PM", "0") or 0)
# Hard per-task billed-input token cap for equal-compute A/B probes (0 = off).
TOKEN_CEIL = int(float(os.environ.get("TOKEN_CEIL_M", "0") or 0) * 1_000_000)
# Claude caches a prompt prefix only when marked with cache_control. Each call
# marks the system prompt and the latest message (using 2 of Claude's 4 cache
# breakpoints) so each turn reads the prior conversation from cache. Other
# providers cache automatically without markers.
CACHE_MARK = "claude" in MODEL.lower()
# the planner wraps up once it has used this share of the task's time
PLAN_SHARE = 0.12
# the worker wraps up when this share is left, to keep time for checking/fixing
CHECK_SHARE = 0.25
# a check or a fix round starts only with this long to work before its wrap-up
MIN_STEP_SEC = 120
MAX_FIX_ROUNDS = 2
# Deliverable watchdog: a task scores 0 if its output path is empty at the end,
# so force an early complete deliverable and keep checking it still exists.
EARLY_DELIVER_STEPS = int(os.environ.get("EARLY_DELIVER_STEPS", "35"))
DELIVER_CHECK_EVERY = 30
MAX_DELIVER_NUDGES = 3

# The evaluator sets OPENAI_BASE_URL and OPENAI_API_KEY for every model. The SDK
# handles quick retries; recover() handles longer backoffs. Calls are
# non-streaming, so a max-effort response can take many minutes before any bytes
# arrive; the timeout matches the egress proxy's 30-minute idle limit.
client = openai.AsyncOpenAI(max_retries=5, timeout=1800)

_GATE = (
    "PLE scoring: a deliverable is capped at 0.4 of its score if ANY hard"
    " constraint (an explicit safety or feasibility requirement, e.g. a code"
    " minimum/maximum, a clearance, a rating, a do-not-exceed) is violated."
    " Treat hard constraints as pass/fail and first-class."
)

PLANNER = (
    "You plan an engineering task that another engineer will carry out in a"
    " Linux container with no internet access. Inspect the task's files with"
    " your tools (bash starts in {workdir}); do NOT create or change any file."
    " Then reply with the plan:\n"
    "1. Each deliverable: its EXACT output path and file format, and exactly"
    " what it must contain (every section/field/number the task names).\n"
    "2. HARD CONSTRAINTS: list every safety/feasibility requirement that must"
    " hold, each with the specific check (formula, code clause, limit) that"
    " decides it. " + _GATE + "\n"
    "3. The data sources and the computational method for each result, and how"
    " to verify it. Prefer recomputation in code over hand calculation."
)

WORKER = (
    "You are an expert engineer working a task in a Linux container with no"
    " internet access. Your tools act inside it; bash starts in {workdir}."
    " FIRST PRIORITY: within your first ~40 steps, write a COMPLETE version of"
    " EVERY deliverable at its EXACT path with real (even if rough) values, so a"
    " gradeable file always exists; then refine it IN PLACE. The last version on"
    " disk is what is graded, and ending with an empty deliverable path scores"
    " ZERO. Do NOT launch a long search or optimization while any deliverable"
    " path is still empty. A"
    " plan follows the task; use it, and correct it where the files show it is"
    " wrong. Compute with code, never by hand. NEVER write placeholder, sample, template, dummy, TODO, or \"to be determined\" values: EVERY number and field must be a real value you actually computed or read from the task's own input files. A deliverable that contains ANY placeholder or unfilled value is a FAILURE even if its structure/format is correct. Write each deliverable at the"
    " EXACT path and in the EXACT format the task asks for, and nowhere else"
    " (stray or misplaced files can fail grading). " + _GATE + " Before you"
    " finish, re-open every deliverable and RE-DERIVE each hard constraint in"
    " code; do not finish while any hard constraint is unmet or unverified."
    " When done, reply without calling a tool: a short summary of each"
    " deliverable, its path, the key results, and the hard-constraint checks"
    " you ran and their outcomes."
)

VERIFIER = (
    "You check an engineer's work on a task in a Linux container. You get the"
    " task, the plan, and the engineer's summary. Open every deliverable with"
    " your tools (bash starts in {workdir}) and check it against the task: the"
    " path, the format, every part the task asks for, and the key numbers,"
    " recomputed. " + _GATE + " Any placeholder, sample, template, dummy, or \"to be determined\" value in a deliverable is an automatic FAIL. Re-derive EVERY hard constraint yourself: if"
    " any is unmet, or stated but not actually verifiable from the files,"
    " that is a fail. Do NOT create or change any file. If everything holds"
    " (all hard constraints verified), reply with the single word PASS and"
    " nothing else. Otherwise reply with a numbered list of the gaps, each"
    " specific enough to fix, hard-constraint failures first."
)


def tool(name, description, **params):
  """Builds an OpenAI function-tool definition dictionary."""
  return {
      "type": "function",
      "function": {
          "name": name,
          "description": description,
          "parameters": {
              "type": "object",
              "properties": {k: {"type": v} for k, v in params.items()},
              "required": list(params),
          },
      },
  }


BASH = tool(
    "bash",
    "Run a bash command (120 s limit) and return its exit code and output.",
    command="string",
)
READ_FILE = tool("read_file", "Read a text file.", path="string")
WRITE_FILE = tool(
    "write_file",
    "Create or overwrite a file; parent folders are created.",
    path="string",
    content="string",
)
WRITE_TOOLS = [BASH, READ_FILE, WRITE_FILE]
READ_TOOLS = [BASH, READ_FILE]


def clip(text):
  """Truncates `text` in the middle if it exceeds `RESULT_CHARS` characters."""
  if len(text) <= RESULT_CHARS:
    return text
  half = RESULT_CHARS // 2
  return (
      f"{text[:half]}\n[... {len(text) - RESULT_CHARS} characters cut"
      f" ...]\n{text[-half:]}"
  )


def marked(messages):
  """Returns the messages to send, marking Claude cache breakpoints."""
  if not CACHE_MARK:
    return messages
  out = list(messages)
  for i in {0, len(out) - 1}:
    m, content = out[i], out[i].get("content")
    if isinstance(content, str) and content:
      out[i] = {
          **m,
          "content": [{
              "type": "text",
              "text": content,
              "cache_control": {"type": "ephemeral"},
          }],
      }
    else:
      out[i] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


# ---------------------------------------------------------------------------
# Task MCP integration
# ---------------------------------------------------------------------------

_READ_VERBS = (
    "get", "list", "read", "search", "view", "find", "fetch", "query",
    "describe", "show", "inspect", "lookup", "download", "count", "stat",
)


def _is_read_only(t):
  """Best-effort guess whether an MCP tool only reads (never mutates) state."""
  ann = t.get("annotations")
  if isinstance(ann, dict) and isinstance(ann.get("readOnlyHint"), bool):
    return ann["readOnlyHint"]
  name = t.get("name", "").lower()
  head = re.split(r"[_\-/.]", name, 1)[0]
  return head in _READ_VERBS or name.startswith(_READ_VERBS)


def _fname(server, tool_name):
  """A safe, unique OpenAI function name for an MCP tool."""
  raw = f"mcp_{server}__{tool_name}"
  safe = re.sub(r"[^a-zA-Z0-9_-]", "_", raw)
  return safe[:64]


def _mcp_def(fname, t):
  """Turns an MCP tool definition into an OpenAI function-tool definition."""
  schema = t.get("inputSchema")
  if not isinstance(schema, dict) or schema.get("type") != "object":
    schema = {"type": "object", "properties": {}}
  schema.setdefault("properties", {})
  desc = (t.get("description") or f"MCP tool {t.get('name')}")[:1024]
  return {
      "type": "function",
      "function": {"name": fname, "description": desc, "parameters": schema},
  }


async def discover_mcp(session):
  """Connects to each task MCP server and returns exposed tools.

  Returns:
    (all_defs, ro_defs, registry): OpenAI tool defs for every MCP tool, the
    subset that looks read-only, and a mapping from function name to
    (MCPClient, original tool name).
  """
  all_defs, ro_defs, registry = [], [], {}
  servers = getattr(session, "mcp_servers", None) or []
  for server in servers:
    name, url = server.get("name") or "mcp", server.get("url")
    if not url:
      continue
    try:
      mcp = taskbridge.MCPClient(session, url, client="ple-pvv")
      await mcp.initialize()
      tools = await mcp.list_tools()
    except Exception as exc:  # pylint: disable=broad-except
      await session.log(f"mcp {name}: discovery failed: {type(exc).__name__}: {exc}")
      continue
    for t in tools:
      fname = _fname(name, t["name"])
      if fname in registry:  # name clash after truncation/sanitising
        fname = _fname(name, f"{t['name']}_{len(registry)}")
      registry[fname] = (mcp, t["name"])
      definition = _mcp_def(fname, t)
      all_defs.append(definition)
      if _is_read_only(t):
        ro_defs.append(definition)
    await session.log(
        f"mcp {name}: {len(tools)} tools ({sum(_is_read_only(t) for t in tools)} read-only)"
    )
  return all_defs, ro_defs, registry


def _mcp_result_text(result):
  """Flattens an MCP tools/call result into text for the model."""
  if not isinstance(result, dict):
    return str(result)
  parts = []
  for item in result.get("content") or []:
    if isinstance(item, dict):
      if item.get("type") == "text":
        parts.append(str(item.get("text", "")))
      else:
        parts.append(json.dumps(item)[:2000])
  if not parts and result.get("structuredContent") is not None:
    parts.append(json.dumps(result["structuredContent"])[:RESULT_CHARS])
  text = "\n".join(parts) if parts else json.dumps(result)[:RESULT_CHARS]
  return ("error: " + text) if result.get("isError") else text


async def run_tool(session, fn):
  """Executes a single tool call in the task container; returns its output."""
  name = fn["name"]
  try:
    args = json.loads(fn["arguments"] or "{}")
    if not isinstance(args, dict):
      raise TypeError("not a JSON object")
    fn["arguments"] = json.dumps(args, allow_nan=False)
  except (TypeError, ValueError) as exc:
    fn["arguments"] = "{}"
    return (
        f"error: the arguments are not a JSON object ({exc}); send the call"
        " again"
    )
  registry = getattr(session, "mcp_registry", {})
  try:
    if name == "bash":
      result = await session.exec(args["command"])
      return clip(f"exit code {result['exit_code']}\n{result['output']}")
    if name == "read_file":
      return clip(
          (await session.read_file(args["path"])).decode("utf-8", "replace")
      )
    if name == "write_file":
      return (
          f"wrote {await session.write_file(args['path'], args['content'])}"
          f" bytes to {args['path']}"
      )
    if name in registry:
      mcp, orig = registry[name]
      try:
        result = await mcp.call_tool(orig, args)
      except Exception as exc:  # pylint: disable=broad-except
        return f"error: MCP {orig}: {type(exc).__name__}: {exc}"
      return clip(_mcp_result_text(result))
    return f"error: there is no tool named {name}"
  # ValueError: content with an unpaired surrogate
  except (taskbridge.TaskError, KeyError, ValueError) as exc:
    return f"error: {type(exc).__name__}: {exc}"


async def recover(session, messages, exc, waits, until):
  """Handles a failed model call and returns whether to retry."""
  status = getattr(exc, "status_code", None)  # None: no HTTP answer
  if status == 400 and CONTEXT_FULL.search(str(exc)):
    return await shorten(session, messages)
  wait = next(waits, None)
  if wait is None or not (
      status is None or status in (408, 409, 429) or status >= 500
  ):
    return False
  left = session.time_left()
  if left is not None and left > until:
    wait = min(wait, left - until)
  await session.log(
      f"model call failed ({str(exc)[:200]}); again in {wait:.0f} s"
  )
  await asyncio.sleep(wait)
  return True


async def shorten(session, messages):
  """Truncates the older half of long tool results to `CUT_KEEP` characters."""
  long = [
      n
      for n, m in enumerate(messages)
      if m["role"] == "tool" and len(m["content"]) > 2 * CUT_KEEP
  ]
  if not long:
    return False
  cut = long[: max(1, len(long) // 2)]
  for n in cut:
    messages[n]["content"] = (
        messages[n]["content"][:CUT_KEEP]
        + "\n[... cut to save context; run the tool again if needed]"
    )
  await session.log(f"context full: cut {len(cut)} old tool results")
  return True


async def _nonempty(session, p):
  try:
    r = await session.exec(f'test -s "{p}" && echo __OK__')
    out = r["output"] if isinstance(r, dict) else getattr(r, "output", "")
    return "__OK__" in (out or "")
  except Exception:
    return False


async def secure_deliverables(session, dpaths):
  """Never-zero guard. For each deliverable: if good, snapshot it (keeper); if a
  .zip is missing/empty, rebuild it from loose files staged in its output dir
  (safety-net); if still bad, restore the last good snapshot."""
  for p in dpaths or []:
    try:
      if not await _nonempty(session, p) and p.endswith(".zip"):
        d, name = p.rsplit("/", 1)
        await session.exec(
            f'cd "{d}" && zip -rq "{name}" . -x "{name}" >/dev/null 2>&1 || true'
        )
      if await _nonempty(session, p):
        await session.exec(f'cp -f "{p}" "{p}.keep" >/dev/null 2>&1 || true')
      else:
        await session.exec(
            f'[ -s "{p}.keep" ] && cp -f "{p}.keep" "{p}" >/dev/null 2>&1 || true'
        )
    except Exception:
      pass


def deliverable_paths(instruction):
  """Absolute deliverable paths the task names (a path under .../output/...)."""
  paths = re.findall(r"`(/[^`]*?/output/[^`]+)`", instruction)
  if not paths:
    paths = re.findall(r"deliverable to `([^`]+)`", instruction)
  out = []
  for p in paths:
    if p not in out:
      out.append(p)
  return out


async def missing_deliverables(session, paths):
  """Returns the subset of `paths` absent or empty inside the task container."""
  missing = []
  for p in paths:
    try:
      r = await session.exec(f'test -s "{p}" && echo __OK__')
      out = r["output"] if isinstance(r, dict) else getattr(r, "output", "")
      if "__OK__" not in (out or ""):
        missing.append(p)
    except Exception:
      pass
  return missing


def prune(messages):
  """Stubs tool results older than the newest LIVE_TOOL_RESULTS, in batches.

  Keeps each stubbed message's role and tool_call_id so the tool_call/result
  pairing stays valid; only its content shrinks. Acts only once the live backlog
  exceeds LIVE_TOOL_RESULTS + COMPACT_SLACK, so the cached prefix is stable
  between compactions. Returns how many results it evicted.
  """
  live = [
      n
      for n, m in enumerate(messages)
      if m.get("role") == "tool"
      and isinstance(m.get("content"), str)
      and not m["content"].endswith(EVICTED_STUB)
  ]
  if len(live) <= LIVE_TOOL_RESULTS + COMPACT_SLACK:
    return 0
  for n in live[:-LIVE_TOOL_RESULTS]:
    messages[n]["content"] = messages[n]["content"][:80] + EVICTED_STUB
  return len(live) - LIVE_TOOL_RESULTS


def conversation(system, session, prompt):
  """Creates the initial `[system, user]` message list for a role."""
  return [
      {"role": "system", "content": system.format(workdir=session.workdir)},
      {"role": "user", "content": prompt},
  ]


async def agent(session, messages, tools, until, final=False, deliverable=None):
  """Runs the tool-calling loop on `messages` until the model answers."""
  # head: the start of an answer cut off at the output limit
  nudges, head, waits = 0, "", iter(RETRY_WAITS)
  steps_done, next_check, deliver_nudges = 0, EARLY_DELIVER_STEPS, 0
  while True:
    evicted = prune(messages)
    if evicted:
      await session.log(f"context: evicted {evicted} old tool result(s) to stubs")
    left = session.time_left()  # None when the task has no time limit
    wrap_up = (left is not None and left < until) or getattr(session, "budget_stop", False)
    if wrap_up and messages[-1:] != [WRAP_UP]:  # asked once, also on a retry
      messages.append(dict(WRAP_UP))
    if left is None:
      timeout = None
    elif wrap_up:
      timeout = min(WRAP_UP_SEC, left)
    else:
      timeout = left - until
    try:
      reply = await asyncio.wait_for(
          client.chat.completions.create(
              model=MODEL,
              messages=marked(messages),
              tools=tools,
              tool_choice="none" if wrap_up else "auto",
              reasoning_effort=EFFORT,
              max_completion_tokens=MAX_OUTPUT_TOKENS,
          ),
          timeout,
      )
    except asyncio.TimeoutError:
      if wrap_up:
        return head
      continue
    except openai.APIError as exc:
      if await recover(session, messages, exc, waits, until):
        continue
      raise
    waits = iter(RETRY_WAITS)
    if reply.usage:
      details = getattr(reply.usage, "prompt_tokens_details", None)
      await session.usage(
          MODEL,
          reply.usage.prompt_tokens,
          reply.usage.completion_tokens,
          getattr(details, "cached_tokens", 0) or 0,
      )
      if TOKEN_CEIL:
        session.cum_prompt = getattr(session, "cum_prompt", 0) + reply.usage.prompt_tokens
        if session.cum_prompt >= TOKEN_CEIL:
          session.budget_stop = True
          await session.log(
              f"token cap: {session.cum_prompt/1e6:.1f}M >= {TOKEN_CEIL/1e6:.1f}M -> wrap up"
          )
      if COST_CEIL:
        c = getattr(details, "cached_tokens", 0) or 0
        fresh = reply.usage.prompt_tokens - c
        session.spend = getattr(session, "spend", 0.0) + (
            fresh * PRICE_IN + c * PRICE_CACHE
            + reply.usage.completion_tokens * PRICE_OUT
        ) / 1e6
        if session.spend >= COST_CEIL:
          session.budget_stop = True
          await session.log(
              f"cost cap: ~${session.spend:.2f} >= ${COST_CEIL:.2f} -> wrap up"
          )
    message, cut = (
        reply.choices[0].message,
        reply.choices[0].finish_reason == "length",
    )
    text = head + (message.content or "")
    if final and text:
      session.final_message = text
    # sent back as returned: Gemini refuses a tool call without its thought
    # signature
    turn = message.model_dump(exclude_none=True)
    if wrap_up or not message.tool_calls:
      turn.pop("tool_calls", None)  # calls made at the wrap-up are not run
      if message.content:
        messages.append(turn)
      if wrap_up or (message.content and not cut) or nudges == MAX_NUDGES:
        return text
      nudges, head = nudges + 1, text
      messages.append({
          "role": "user",
          "content": (
              "Your reply was cut off; continue where it stopped."
              if cut
              else "Continue, and finish with your answer."
          ),
      })
      continue
    nudges, head = 0, ""
    messages.append(turn)
    for call in turn["tool_calls"]:
      await session.log(
          f"{call['function']['name']} {call['function']['arguments'][:200]}"
      )
      content = await run_tool(session, call["function"])
      messages.append(
          {"role": "tool", "tool_call_id": call["id"], "content": content}
      )
    if left is not None:
      messages[-1]["content"] += (
          f"\n[{int((session.time_left() - until) // 60)} minutes left for this"
          " step]"
      )
    steps_done += 1
    if deliverable and steps_done >= next_check and deliver_nudges < MAX_DELIVER_NUDGES:
      next_check = steps_done + DELIVER_CHECK_EVERY
      missing = await missing_deliverables(session, deliverable)
      if missing:
        deliver_nudges += 1
        await session.log(f"deliverable watchdog: {len(missing)} path(s) empty")
        messages.append({
            "role": "user",
            "content": (
                "STOP — these deliverable path(s) are still empty: "
                + ", ".join(missing)
                + ". You must have a COMPLETE gradeable file at each path."
                " Write your best complete version there NOW with real values"
                " (no placeholders), then keep refining in place. An empty"
                " deliverable path scores ZERO."
            ),
        })


async def solve(session):
  """Executes the planner, worker, and verifier loop for `session`."""
  total = session.time_left()

  def until(share):
    return 0 if total is None else total * share

  def time_for(wrap_up):
    left = session.time_left()
    return left is None or left - wrap_up >= MIN_STEP_SEC

  # Connect to the task's MCP servers (documents/spreadsheets/email/CAD), if
  # any. Worker gets every MCP tool; planner/verifier get the read-only subset.
  mcp_all, mcp_ro, registry = await discover_mcp(session)
  session.mcp_registry = registry
  worker_tools = WRITE_TOOLS + mcp_all
  read_tools = READ_TOOLS + mcp_ro

  task = session.instruction
  plan = await agent(
      session,
      conversation(PLANNER, session, task),
      read_tools,
      until(1 - PLAN_SHARE),
  )
  await session.log(f"plan: {plan[:1000]}")
  dpaths = deliverable_paths(task)
  if dpaths:
    await session.log(f"deliverables: {dpaths}")
  work = conversation(WORKER, session, f"{task}\n\n## Plan\n{plan}")
  summary = await agent(session, work, worker_tools, until(CHECK_SHARE), final=True, deliverable=dpaths)
  await secure_deliverables(session, dpaths)
  for _ in range(MAX_FIX_ROUNDS):
    if not time_for(until(CHECK_SHARE / 2)):
      break
    review = (
        f"## Task\n{task}\n\n## Plan\n{plan}\n\n## The engineer's"
        f" summary\n{summary}"
    )
    verdict = await agent(
        session,
        conversation(VERIFIER, session, review),
        read_tools,
        until(CHECK_SHARE / 2),
    )
    await session.log(f"verifier: {verdict[:1000]}")
    # PASS alone in any letter case (Markdown emphasis and a full stop aside),
    # or an empty reply, names no gaps
    if verdict.strip("*_. \r\n\t").upper() in ("", "PASS") or not time_for(
        WRAP_UP_SEC
    ):
      break
    work.append({
        "role": "user",
        "content": (
            "A reviewer checked your files and found these"
            f" gaps:\n{verdict}\n\nFix them, then reply with your updated"
            " summary."
        ),
    })
    summary = (
        await agent(session, work, worker_tools, WRAP_UP_SEC, final=True, deliverable=dpaths)
        or summary
    )
    await secure_deliverables(session, dpaths)
  await secure_deliverables(session, dpaths)
  return summary or session.final_message
