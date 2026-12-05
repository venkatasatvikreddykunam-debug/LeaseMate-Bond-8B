"""Public ACP gateway. Run this script, not agent.run() in a notebook kernel."""
import asyncio
import json
import os
import shutil
from pathlib import Path
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatMessage, ChatAcknowledgement, TextContent, StartSessionContent, MetadataContent, ResourceContent, chat_protocol_spec)
from engine import Store, clean_prompt
from coordinator import Coordinator, HELP
import services


ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("LEASEMATE_DATA_DIR", str(ROOT / "data")))
store = Store(DATA)
model_info = services.assert_8b()  # Fail closed: no undisclosed model substitution.
coordinator = Coordinator(store, model_info)
seed = os.environ.get("AGENT_SEED_PHRASE") or os.environ.get("SUBLETGUARD_SEED")
if not seed:
    raise RuntimeError("Enter AGENT_SEED_PHRASE in the notebook's hidden prompt")
agent = Agent(name="LeaseMate Bond 8B", seed=seed + ":leasemate-bond8b:v1", port=8001,
              mailbox=True, publish_agent_details=True, readme_path=str(ROOT / "AGENT_README.md"),
              description="Llama 3.1 8B housing coordinator: discover supplied/public listings, check room-photo preferences and quoted lease evidence, then explain matches and unknowns inside ASI:One.",
              handle_messages_concurrently=True)
protocol = Protocol(spec=chat_protocol_spec)
owner_locks = {}
model_lock = asyncio.Lock()


async def reply(ctx, sender, text):
    text = str(text) or "No result was produced."
    # Each outgoing fragment has a unique ACP message ID. Limit response size.
    for start in range(0, min(len(text), 30000), 9000):
        await ctx.send(sender, ChatMessage(content=[TextContent(type="text", text=text[start:start + 9000])]))


def resources(message):
    found = []
    for block in message.content:
        if not isinstance(block, ResourceContent):
            continue
        for resource in (block.resource if isinstance(block.resource, list) else [block.resource]):
            metadata = resource.metadata or {}
            candidates = [resource.uri] + [metadata.get(k, "") for k in ("url", "uri", "source", "image_url", "download_url")]
            url = next((x for x in candidates if isinstance(x, str) and x.startswith("https://")), None)
            if url:
                found.append((url, metadata.get("filename", metadata.get("name", "attachment"))))
    return found[:4]


def delete_case(owner):
    # Called only for explicit '/reset confirm CASE_ID', never by a model tool.
    folder = store.folder(owner)
    shutil.rmtree(folder)
    with store.lock:
        store.db.execute("DELETE FROM cases WHERE owner=?", (owner,))
        store.db.execute("DELETE FROM events WHERE owner=?", (owner,))
        store.db.commit()


@protocol.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
    if any(isinstance(x, StartSessionContent) for x in msg.content):
        await ctx.send(sender, ChatMessage(content=[MetadataContent(type="metadata", metadata={"attachments": "true"})]))
    text = clean_prompt("\n".join(x.text for x in msg.content if isinstance(x, TextContent)), agent.address)
    uploads = resources(msg)
    if not text and not uploads:
        return
    owner = f"{sender}:{ctx.session}"
    if owner not in owner_locks:
        if len(owner_locks) >= 40:
            await reply(ctx, sender, "This demo has reached its 40-conversation capacity. Contact the operator.")
            return
        owner_locks[owner] = asyncio.Lock()
    lock = owner_locks[owner]
    if lock.locked():
        await reply(ctx, sender, "Your previous turn is still running. Please wait for its result.")
        return
    async with lock:
        case = store.load(owner)
        message_id = str(msg.msg_id)
        if message_id in case["seen_messages"]:
            return
        case["seen_messages"] = (case["seen_messages"] + [message_id])[-128:]
        store.save(owner, case)
        if text == "/reset":
            await reply(ctx, sender, f"This permanently clears only this conversation's local case and uploads. To confirm, send /reset confirm {case['case_id']}")
            return
        if text == f"/reset confirm {case['case_id']}":
            delete_case(owner)
            await reply(ctx, sender, "This case and its local uploads were cleared.\n" + HELP)
            return
        # Limit costly work for a public demo. Simple /help and /status stay available.
        with store.lock:
            requests_so_far = sum(x[0] for x in store.db.execute("SELECT COUNT(*) FROM events WHERE owner=? AND tool='user_request'", (owner,)).fetchall())
        if requests_so_far >= int(os.getenv("LEASEMATE_MAX_REQUESTS", "300")) and text not in {"/status", "/help", "/model", "/tests", "/forget", "/compare"}:
            await reply(ctx, sender, "This conversation reached the operator-configured request allowance. Start a new chat or ask the operator to increase LEASEMATE_MAX_REQUESTS.")
            return
        store.event(owner, "user_request", "started", {"attachments": len(uploads)})
        try:
            notices = []
            for url, filename in uploads:
                # Network/model work runs off the event loop; Store methods use an RLock.
                try:
                    notices.append(await run_serial(coordinator.ingest, owner, url, filename))
                except Exception as exc:
                    notices.append("Attachment not accepted: " + (str(exc)[:300] if isinstance(exc, ValueError) else type(exc).__name__))
            if notices:
                await reply(ctx, sender, "\n".join(notices))
            if not text:
                await reply(ctx, sender, "Evidence stored when accepted above. Set visual/lease criteria or send /scout or /trace.")
                return
            if not text.startswith("/") or text.startswith(("/scout", "/trace", "/search", "/url")):
                await reply(ctx, sender, "Bond is coordinating this request. Source and model calls may take a minute.")
            result = await run_serial(coordinator.run, owner, text[:6000])
            await reply(ctx, sender, result)
            ctx.logger.info("Completed an ACP turn; private content not logged.")
        except Exception as exc:
            store.event(owner, "user_request", "failed", {"error_type": type(exc).__name__})
            explanation = str(exc)[:400] if isinstance(exc, ValueError) else type(exc).__name__
            await reply(ctx, sender, "Request could not finish: " + explanation + ". No successful review is claimed. Send /status or /help and retry after correcting the input/service.")


@protocol.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


# Serialize expensive GPU work; Store independently serializes SQLite access.
async def run_serial(function, *args):
    async with model_lock:
        return await asyncio.to_thread(function, *args)


agent.include(protocol, publish_manifest=True)

if __name__ == "__main__":
    (ROOT / "agent_address.txt").write_text(agent.address)
    print("BOND_MODEL=" + json.dumps(model_info), flush=True)
    print("AGENT_ADDRESS=" + agent.address, flush=True)
    print("CHAT=https://asi1.ai/ai/" + agent.address, flush=True)
    agent.run()
