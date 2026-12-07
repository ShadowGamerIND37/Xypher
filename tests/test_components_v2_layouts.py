from __future__ import annotations

from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from utils.emoji import CROSS, INFO, LOADING, TICK, ZWARNING
from ai_agent.approvals import ApprovalLayoutView
from ai_agent.models import (
    AgentResponse,
    ApprovalRequest,
    ExecutionPlan,
    GeneratedAttachment,
    PlannedStep,
    RiskLevel,
    ToolResult,
)
from ai_agent.output_engine import AIChatOutputLayoutView, ExtractedCodeBlock, V2PagedOutputView, paginate_markdown
from ai_agent.report_ui import AgentReportLayoutView
from ai_agent.v3.progress import DiscordProgressTracker, ProjectDeliveryLayoutView
from ai_agent.v3.task_manager import V3TaskRecord
from utils.cv2 import (
    ERROR_COLOR,
    INFO_COLOR,
    SUCCESS_COLOR,
    WARNING_COLOR,
    ConfirmationLayoutView,
    CV2Embed,
    create_container,
    create_error_box,
    create_info_box,
    create_layout_view,
    create_processing_box,
    create_success_box,
    create_task_status,
    create_warning_box,
)


def _text_content(view: discord.ui.LayoutView) -> str:
    return "\n".join(
        item.content
        for item in view.walk_children()
        if isinstance(item, discord.ui.TextDisplay)
    )


def _nested_items(view: discord.ui.LayoutView):
    return list(view.walk_children())


def _interaction(user_id: int = 100) -> SimpleNamespace:
    return SimpleNamespace(
        user=SimpleNamespace(id=user_id, guild_permissions=SimpleNamespace(administrator=False, manage_messages=False, manage_guild=False)),
        guild=None,
        message=SimpleNamespace(edit=AsyncMock(), delete=AsyncMock()),
        response=SimpleNamespace(
            edit_message=AsyncMock(),
            send_message=AsyncMock(),
            defer=AsyncMock(),
        ),
        followup=SimpleNamespace(send=AsyncMock()),
    )


def test_cv2_embed_converts_legacy_embed_content_and_media():
    embed = discord.Embed(
        title="Release notes",
        description="**Markdown** remains intact.",
        color=discord.Color.blurple(),
        url="https://example.com/releases",
        timestamp=discord.utils.utcnow(),
    )
    embed.set_author(name="Xypher", icon_url="https://example.com/author.png")
    embed.add_field(name="Changes", value="Added a V2 layout", inline=False)
    embed.set_thumbnail(url="https://example.com/thumbnail.png")
    embed.set_image(url="https://example.com/banner.png")
    embed.set_footer(text="Requested by a moderator", icon_url="https://example.com/footer.png")

    view = CV2Embed.from_embed(embed)
    text = _text_content(view)
    assert view.has_components_v2()
    assert view.container.accent_colour == embed.color.value
    assert "Release notes" in text
    assert "https://example.com/releases" in text
    assert "**Markdown** remains intact." in text
    assert "**Changes**\nAdded a V2 layout" in text
    assert "Xypher" in text and "Requested by a moderator" in text
    assert "<t:" in text
    media = [item for item in _nested_items(view) if isinstance(item, (discord.ui.Thumbnail, discord.ui.MediaGallery))]
    assert len(media) == 2

    description_only = CV2Embed.from_embed(discord.Embed(description="A status without an embed title."))
    assert _text_content(description_only) == "A status without an embed title."


def test_status_boxes_are_native_markdown_components_with_distinct_accents():
    cases = [
        (create_success_box("Saved", "**bold** and [linked](https://example.com)"), SUCCESS_COLOR),
        (create_error_box("Failed", "Use `code` here"), ERROR_COLOR),
        (create_warning_box("Careful", "A warning"), WARNING_COLOR),
        (create_info_box("Note", "Some details"), INFO_COLOR),
    ]
    for view, color in cases:
        assert isinstance(view, discord.ui.LayoutView)
        assert view.has_components_v2()
        assert view.container.accent_colour == color
        assert any(isinstance(item, discord.ui.Separator) for item in _nested_items(view))
    assert "**bold**" in _text_content(cases[0][0])
    assert "[linked](https://example.com)" in _text_content(cases[0][0])
    assert "`code`" in _text_content(cases[1][0])
    assert TICK in _text_content(cases[0][0])
    assert CROSS in _text_content(cases[1][0])
    assert ZWARNING in _text_content(cases[2][0])
    assert INFO in _text_content(cases[3][0])
    assert LOADING in _text_content(create_processing_box("Loading", "Working"))


def test_processing_and_task_status_support_progress_and_terminal_states():
    processing = create_processing_box("Indexing", "Reading files", step=2, total_steps=4, elapsed="1.3s")
    assert "50%" in _text_content(processing)
    assert "Step 2/4" in _text_content(processing)
    assert processing.container.accent_colour == INFO_COLOR

    completed = create_task_status("Build", "completed", "Ready", details=["12 files"], step=3, total_steps=3)
    failed = create_task_status("Build", "failed", "Compiler failed")
    assert completed.container.accent_colour == SUCCESS_COLOR
    assert failed.container.accent_colour == ERROR_COLOR
    assert "12 files" in _text_content(completed)


def test_layout_builders_split_long_text_and_enforce_discord_container_limits():
    text = "word " * 2100
    view = create_layout_view(text, accent_color=0x123456)
    displays = [item.content for item in _nested_items(view) if isinstance(item, discord.ui.TextDisplay)]
    assert len(displays) > 1
    assert "".join(displays) == text
    assert all(len(part) <= 4000 for part in displays)
    assert all(container.accent_colour == 0x123456 for container in view.children)

    with pytest.raises(ValueError, match="at most 10 children"):
        create_container(*(discord.ui.TextDisplay(str(index)) for index in range(11)))


def test_logging_emoji_layout_splits_children_across_valid_containers(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = Path(__file__).resolve().parents[1] / "bot" / "cogs" / "commands" / "logging.py"
    spec = importlib.util.spec_from_file_location("xypher_logging_layout_test", source)
    assert spec and spec.loader
    logging_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(logging_module)

    view = logging_module.CV2EmbedAdapter("Emoji Added")
    view.add_field("Emoji", "<:wave:123456789012345678> :wave:", inline=True)
    view.add_field("ID", "123456789012345678", inline=True)
    view.add_field("Animated", "No", inline=True)
    view.add_field("Created by", "@moderator", inline=True)
    view.set_footer(text="Emoji ID: 123456789012345678")

    assert view.has_components_v2()
    assert len(view.children) == 2
    assert all(len(container.children) <= 10 for container in view.children)
    content = _text_content(view)
    assert "Emoji Added" in content
    assert "Created by" in content
    assert "Emoji ID: 123456789012345678" in content


def test_confirmation_layout_wires_callbacks_and_restricts_interaction_owner():
    confirmed = AsyncMock()
    cancelled = AsyncMock()
    view = ConfirmationLayoutView(
        "Confirm cleanup",
        "This action cannot be undone.",
        requester_id=7,
        on_confirm=confirmed,
        on_cancel=cancelled,
    )
    assert view.has_components_v2()
    assert view.confirm_button.custom_id != view.cancel_button.custom_id

    unauthorized = _interaction(user_id=8)
    # The denial is sent as a V2 ephemeral status instead of invoking either callback.
    async def run():
        await view.confirm_button.callback(unauthorized)
        authorized = _interaction(user_id=7)
        await view.cancel_button.callback(authorized)
        return authorized

    authorized = __import__("asyncio").run(run())
    confirmed.assert_not_awaited()
    cancelled.assert_awaited_once()
    assert unauthorized.response.send_message.await_args.kwargs["view"].has_components_v2()
    assert authorized.response.send_message.await_count == 0


def test_ai_output_layout_preserves_pages_and_wires_v2_interactions():
    body = "## Start\n" + ("Carefully preserved paragraph text.\n" * 700) + "\nFINAL_LAYOUT_SENTINEL"
    attachment = GeneratedAttachment(filename="project.zip", content=b"PK\x03\x04", content_type="application/zip")
    blocks = [ExtractedCodeBlock(language="python", code="print('ok')", filename="snippet.py", index=1)]
    view = AIChatOutputLayoutView(
        title="AI result",
        full_text=body,
        requester_id=100,
        attachments=[attachment],
        code_blocks=blocks,
        accent_color=0x123456,
        metadata="MODEL: gpt-test · 1.2s",
        on_transform=AsyncMock(),
        on_regenerate=AsyncMock(),
    )
    assert isinstance(view, discord.ui.LayoutView)
    assert view.has_components_v2()
    assert view.container.accent_colour == 0x123456
    assert "MODEL: gpt-test · 1.2s" in view._title_display.content
    assert any(isinstance(item, discord.ui.File) for item in _nested_items(view))
    assert len(view.pages) > 1
    assert "FINAL_LAYOUT_SENTINEL" in view.pages[-1]
    assert any(isinstance(item, discord.ui.Select) for item in _nested_items(view))
    labels = [item.label for item in _nested_items(view) if isinstance(item, discord.ui.Button)]
    assert {"Read All", "Download ZIP", "TL;DR", "Deep Dive", "Save .md", "Plain Text", "Regenerate", "Dismiss"} <= set(labels)
    assert len({item.custom_id for item in _nested_items(view) if isinstance(item, discord.ui.Button)}) == len(labels)
    assert all(len(container.children) <= 10 for container in view.children)

    interaction = _interaction()
    __import__("asyncio").run(view._buttons["next"].callback(interaction))
    assert view.index == 1
    interaction.response.edit_message.assert_awaited_once_with(view=view)
    assert view._body_display.content == view.pages[1]


def test_ai_output_layout_previews_generated_images_inside_the_card():
    attachment = GeneratedAttachment(
        filename="chart.png",
        content=b"fake-png-bytes",
        description="Revenue by month",
        content_type="image/png",
    )
    view = AIChatOutputLayoutView(
        title="Data Analysis",
        full_text="Chart is attached.",
        requester_id=100,
        attachments=[attachment],
        accent_color=0xF59E0B,
    )

    gallery = next(item for item in _nested_items(view) if isinstance(item, discord.ui.MediaGallery))
    payload = gallery.to_component_dict()
    assert payload["items"][0]["media"]["url"] == "attachment://chart.png"
    assert payload["items"][0]["description"] == "Revenue by month"
    assert view.container.accent_colour == 0xF59E0B


def test_markdown_pagination_keeps_boundary_whitespace_and_balances_fences():
    text = "  lead\n\n" + "```python\n" + "x = 1\n" * 600 + "```\n\nend  "
    pages = paginate_markdown(text, page_limit=900)
    assert len(pages) > 2
    assert all(len(page) <= 900 for page in pages)
    assert all(page.count("```") % 2 == 0 for page in pages)
    # Page-level code-fence balancing adds synthetic fence markers only; source
    # leading/trailing whitespace remains visible and the final content survives.
    assert pages[0].startswith("  lead")
    assert "end  " in pages[-1]


def test_agent_report_and_approval_are_components_v2_with_controls():
    result = ToolResult(
        tool_name="create_text_channel",
        success=True,
        summary="Created a support channel",
        verified=True,
        reversible=True,
        operation_id="op-123",
        entities_referenced=[{"type": "channel", "id": "77"}],
    )
    response = AgentResponse(
        text="Created the requested channel.",
        request_id="req-123",
        results=[result],
        instruction="Create a support channel",
        model_used="provider/model",
        elapsed_ms=1250,
        requester_id=100,
        attachments=[GeneratedAttachment(filename="project.zip", content=b"zip")],
    )
    report = AgentReportLayoutView(
        response=response,
        requester_id=100,
        on_undo=AsyncMock(return_value=(1, 0, ["rolled back"])),
        on_rerun=AsyncMock(),
    )
    assert report.has_components_v2()
    assert "Created the requested channel." in _text_content(report)
    report_labels = {item.label for item in _nested_items(report) if isinstance(item, discord.ui.Button)}
    assert {"Read All", "Download ZIP", "Inspect Steps", "Undo Change", "Export JSON", "Save .md", "Re-run", "Dismiss"} <= report_labels

    now = datetime.now(timezone.utc)
    plan = ExecutionPlan(
        plan_id="plan-1",
        guild_id=10,
        channel_id=20,
        requester_id=100,
        instruction="Create a support channel",
        steps=[PlannedStep(0, "create_text_channel", {}, RiskLevel.HIGH, "Create #support")],
    )
    approval = ApprovalRequest(
        approval_id="apr-123",
        guild_id=10,
        channel_id=20,
        requester_id=100,
        plan_hash="a" * 64,
        plan=plan,
        summary="Create a new support channel",
        affected_resources=[{"type": "channel", "id": "77", "name": "support"}],
        created_at=now,
        expires_at=now + timedelta(minutes=5),
    )
    approval_view = ApprovalLayoutView(approval, AsyncMock(), AsyncMock())
    assert approval_view.has_components_v2()
    assert "Proposed plan" in _text_content(approval_view)
    assert {item.label for item in _nested_items(approval_view) if isinstance(item, discord.ui.Button)} == {
        "Approve & Execute",
        "Cancel",
    }


def test_ticket_setup_and_runtime_interfaces_are_native_components_v2(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ticket_path = Path(__file__).resolve().parents[1] / "bot" / "cogs" / "commands" / "ticket.py"
    spec = importlib.util.spec_from_file_location("xypher_ticket_components_test", ticket_path)
    assert spec is not None and spec.loader is not None
    ticket_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ticket_module)

    context = SimpleNamespace(
        author=SimpleNamespace(id=100),
        guild=SimpleNamespace(id=10),
        channel=SimpleNamespace(id=20),
    )
    cog = SimpleNamespace()
    config = {
        "panel_type": "button",
        "embed_title": "Support tickets",
        "embed_description": "Choose a category to get help.",
        "embed_color": 0x5865F2,
        "embed_image_url": "https://example.com/banner.png",
        "embed_thumbnail_url": "https://example.com/icon.png",
    }
    categories = [
        {"category_id": 1, "name": "General", "emoji": "🎫", "button_style": discord.ButtonStyle.primary.value},
        {"category_id": 2, "name": "Billing", "emoji": "💳", "button_style": discord.ButtonStyle.secondary.value},
    ]
    views = [
        ticket_module.EmbedEditorView(cog, context, SimpleNamespace(id=30), "button"),
        ticket_module.CategoryConfigView(cog, context),
        ticket_module.TicketPanelSelect(cog, config, categories),
        ticket_module.TicketPanelButtons(cog, config, categories),
        ticket_module.TicketActionsView(cog, 40, 1, heading="Welcome", description="Tell us what happened.", mentions=["<@100>"]),
        ticket_module.ClosedTicketActionsView(cog, 40, 1, creator_id=100, category_name="General"),
    ]

    for view in views:
        assert isinstance(view, discord.ui.LayoutView)
        assert view.has_components_v2()
        view.to_components()
    assert {item.label for item in _nested_items(views[0]) if isinstance(item, discord.ui.Button)} == {
        "Title", "Description", "Image URL", "Thumbnail URL", "Submit & Continue"
    }
    assert {item.label for item in _nested_items(views[3]) if isinstance(item, discord.ui.Button)} == {
        "General", "Billing"
    }
    assert views[2].is_persistent() and views[3].is_persistent()
    assert views[4].is_persistent() and views[5].is_persistent()
    assert "Support tickets" in _text_content(views[2])
    assert "Ticket Closed" in _text_content(views[5])


@pytest.mark.asyncio
async def test_progress_tracker_and_project_delivery_use_layout_views_and_keep_controls():
    record = V3TaskRecord(task_id="task-1", guild_id=1, user_id=2, kind="project", title="Build")
    message = SimpleNamespace(edit=AsyncMock())
    tracker = DiscordProgressTracker("Project Builder", record, message=message, min_edit_interval=0)
    await tracker.update("planning", "Designing project structure", 1, 4, force=True)
    args = message.edit.await_args.kwargs
    assert args["content"] is None
    assert args["embeds"] == []
    assert args["attachments"] == []
    assert isinstance(args["view"], discord.ui.LayoutView)
    assert args["view"].has_components_v2()
    assert "25%" in _text_content(args["view"])

    attachment = GeneratedAttachment(filename="project.zip", content=b"PK\x03\x04", content_type="application/zip")
    generated = SimpleNamespace(path="src/main.py", content="print('hello')", size_bytes=14)
    delivery = ProjectDeliveryLayoutView(
        requester_id=2,
        attachments=[attachment],
        generated_files=[generated],
        title="Project ready",
        full_text="A generated project with one Python file.",
    )
    assert delivery.has_components_v2()
    assert "Project ready" in _text_content(delivery)
    assert any(isinstance(item, discord.ui.Select) for item in _nested_items(delivery))
    assert "Download ZIP" in {item.label for item in _nested_items(delivery) if isinstance(item, discord.ui.Button)}


@pytest.mark.asyncio
async def test_ticket_command_actions_dispatch_v2_statuses_and_close_controls(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ticket_path = Path(__file__).resolve().parents[1] / "bot" / "cogs" / "commands" / "ticket.py"
    spec = importlib.util.spec_from_file_location("xypher_ticket_action_test", ticket_path)
    assert spec is not None and spec.loader is not None
    ticket_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ticket_module)

    class FakeDatabase:
        row = None
        executed = []

        def fetchone(self, query, params=()):
            if "FROM ticket_categories" in query:
                return {"name": "General"}
            return self.row

        def execute(self, query, params=()):
            self.executed.append((query, params))

    db = FakeDatabase()
    ticket_cog = SimpleNamespace(db=db)
    actor = SimpleNamespace(id=7, mention="<@7>")
    creator = SimpleNamespace(id=101, mention="<@101>", send=AsyncMock())
    channel = SimpleNamespace(
        id=40,
        mention="<#40>",
        set_permissions=AsyncMock(),
        edit=AsyncMock(),
        send=AsyncMock(),
    )
    guild = SimpleNamespace(id=10, name="Support Guild", get_member=Mock(return_value=creator))
    ctx = SimpleNamespace(guild=guild, channel=channel, author=actor, interaction=None, send=AsyncMock())
    monkeypatch.setattr(ticket_module, "log_ticket_action", AsyncMock())

    async def premium_limit(guild_id, feature):
        return feature == "ticket_claim"

    from utils import premium_db

    monkeypatch.setattr(premium_db, "get_limit", premium_limit)
    closed_category = SimpleNamespace(id=90)
    monkeypatch.setattr(
        ticket_module,
        "get_or_create_closed_category",
        AsyncMock(return_value=closed_category),
    )

    def open_ticket(**overrides):
        ticket = {
            "closed_at": None,
            "closed_by_id": None,
            "creator_id": creator.id,
            "category_db_id": 3,
            "is_locked": 0,
            "is_claimed": 0,
            "claimed_by_id": None,
        }
        ticket.update(overrides)
        return ticket

    db.row = open_ticket()
    await ticket_module.TicketCog._dispatch_action(ticket_cog, ctx, "lock")
    channel.set_permissions.assert_awaited_with(creator, send_messages=False)
    assert ctx.send.await_args.kwargs["view"].has_components_v2()
    assert any("SET is_locked=1" in query for query, _ in db.executed)

    ctx.send.reset_mock()
    channel.set_permissions.reset_mock()
    db.row = open_ticket(is_locked=1)
    await ticket_module.TicketCog._dispatch_action(ticket_cog, ctx, "unlock")
    channel.set_permissions.assert_awaited_with(creator, send_messages=True)
    assert ctx.send.await_args.kwargs["view"].has_components_v2()
    assert any("SET is_locked=0" in query for query, _ in db.executed)

    ctx.send.reset_mock()
    db.row = open_ticket()
    await ticket_module.TicketCog._dispatch_action(ticket_cog, ctx, "claim")
    assert ctx.send.await_args.kwargs["view"].has_components_v2()
    assert any("SET is_claimed=1" in query for query, _ in db.executed)

    ctx.send.reset_mock()
    db.row = open_ticket()
    await ticket_module.TicketCog._dispatch_action(ticket_cog, ctx, "close")
    channel.edit.assert_awaited_once_with(category=closed_category)
    closed_view = channel.send.await_args.kwargs["view"]
    assert isinstance(closed_view, ticket_module.ClosedTicketActionsView)
    assert closed_view.has_components_v2()
    assert ctx.send.await_args.kwargs["view"].has_components_v2()
    assert any("SET closed_by_id" in query for query, _ in db.executed)


def test_minecraft_status_panel_is_components_v2_and_keeps_refresh_control(tmp_path, monkeypatch):
    import sys
    from types import ModuleType

    monkeypatch.chdir(tmp_path)
    mcstatus = ModuleType("mcstatus")
    mcstatus.JavaServer = object
    mcstatus.BedrockServer = object
    monkeypatch.setitem(sys.modules, "mcstatus", mcstatus)

    minecraft_path = Path(__file__).resolve().parents[1] / "bot" / "cogs" / "commands" / "minecraft.py"
    spec = importlib.util.spec_from_file_location("xypher_minecraft_components_test", minecraft_path)
    assert spec is not None and spec.loader is not None
    minecraft_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(minecraft_module)

    embed = discord.Embed(
        title=f"{minecraft_module.EMOJI_STATUS_ONLINE} Minecraft Server Status",
        color=discord.Color.green(),
    )
    embed.add_field(name=f"{minecraft_module.EMOJI_INFO} Server Information", value="`play.example.net`", inline=False)
    embed.add_field(name=f"{minecraft_module.EMOJI_PLAYERS} Players", value="`5/20`", inline=False)
    embed.set_image(url="attachment://status.png")
    embed.set_footer(text="Last updated")
    view = minecraft_module.MinecraftView(
        bot=None,
        server_type="java",
        ip="play.example.net",
        port=None,
        user_id=7,
        embed=embed,
    )

    assert isinstance(view, discord.ui.LayoutView)
    assert view.has_components_v2()
    assert "Minecraft Server Status" in _text_content(view)
    assert "play.example.net" in _text_content(view)
    assert "5/20" in _text_content(view)
    assert view.refresh_button is not None
    assert view.refresh_button.emoji.name == "iconLoad"
    view.to_components()


def test_leveling_placeholder_panel_preserves_configuration_and_exposes_v2_help(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    leveling_path = Path(__file__).resolve().parents[1] / "bot" / "cogs" / "commands" / "leveling.py"
    spec = importlib.util.spec_from_file_location("xypher_leveling_components_test", leveling_path)
    assert spec is not None and spec.loader is not None
    leveling_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(leveling_module)

    embed = discord.Embed(
        title=f"{TICK} Leveling Configuration Updated",
        description="**XP per Message:** 20",
        color=0x57F287,
    )
    embed.add_field(name="Level Up Message", value="Welcome {user} to {server}", inline=False)
    embed.set_footer(text="Saved settings")
    view = leveling_module.PlaceholdersView(embed)
    assert view.has_components_v2()
    assert "Leveling Configuration Updated" in _text_content(view)
    assert "Welcome {user} to {server}" in _text_content(view)
    assert "Saved settings" in _text_content(view)
    assert any(isinstance(item, discord.ui.Button) and item.label == "Show Placeholders" for item in _nested_items(view))
    view.to_components()
