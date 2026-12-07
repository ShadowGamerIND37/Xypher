# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Live Discord Progress, Pagination & Actions     ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import io
import time
from typing import Awaitable, Callable, List, Optional

import discord

from ..emojis import (
    ARROWRED,
    CODEBASE,
    CROSS,
    DELETE_ALT1,
    INDEX,
    LOADING,
    SYSTEM,
    THUNDER,
    TICK,
    TIME,
    ZARROW,
    ZBACK,
    ZROCKET,
    ZWARNING,
)
from ..models import GeneratedAttachment
from ..output_engine import V2PagedOutputView
from .task_manager import TaskState, V3TaskRecord


def _partial_emoji(raw: str) -> Optional[discord.PartialEmoji]:
    try:
        return discord.PartialEmoji.from_str(raw)
    except Exception:
        return None


def _render_bar(step: int, total: int, width: int = 10) -> str:
    if total <= 0:
        return f"`{'█' * width}` **100%**"
    ratio = max(0.0, min(1.0, step / total))
    filled = int(round(ratio * width))
    return f"`{'█' * filled}{'░' * (width - filled)}` **{int(round(ratio * 100))}%**"


def attachments_to_discord_files(attachments: List[GeneratedAttachment]) -> List[discord.File]:
    """Convert GeneratedAttachment artifacts into fresh discord.File instances ready for upload."""
    return [discord.File(io.BytesIO(att.content), filename=att.filename) for att in attachments]


class DiscordProgressTracker:
    """
    Rate-limit-safe live Discord embed progress updater for long-running AI V3 tasks.
    Throttles edits to <=1 edit per 1.8s so Discord never rate-limits progress updates.
    """

    def __init__(
        self,
        title: str,
        task_record: V3TaskRecord,
        message: Optional[discord.Message] = None,
        min_edit_interval: float = 1.8,
    ):
        self.title = title
        self.record = task_record
        self.message = message
        self.min_edit_interval = min_edit_interval
        self._last_edit_monotonic: float = 0.0
        self._history: List[str] = []

    def build_embed(self, stage: str, detail: str, step: int, total: int, finished: bool = False, failed: bool = False) -> discord.Embed:
        if failed:
            color = 0xEF4444
            icon = CROSS
        elif finished:
            color = 0x10B981
            icon = TICK
        else:
            color = 0x5865F2
            icon = LOADING

        elapsed_s = self.record.elapsed_ms / 1000.0
        lines = [
            f"> {icon} **{stage.capitalize()}** — {detail}",
            f"> {_render_bar(step, total)} • {TIME} `{elapsed_s:.1f}s`",
        ]
        if self._history:
            lines.append("")
            lines.extend(self._history[-6:])

        embed = discord.Embed(
            title=f"{THUNDER} {self.title}",
            description="\n".join(lines)[:3900],
            color=color,
            timestamp=discord.utils.utcnow(),
        )
        footer = f"Task: {self.record.task_id}"
        if not finished and not failed:
            footer += f" • Cancel anytime with `ai cancel {self.record.task_id}`"
        embed.set_footer(text=footer)
        return embed

    def build_view(self, stage: str, detail: str, step: int, total: int, finished: bool = False, failed: bool = False) -> discord.ui.LayoutView:
        """Build the same live task status as a native Components V2 card."""
        from utils.cv2 import create_error_box, create_processing_box, create_success_box

        elapsed_s = self.record.elapsed_ms / 1000.0
        title = f"{THUNDER} {self.title}"
        footer = f"Task: {self.record.task_id}"
        if not finished and not failed:
            footer += f" · Cancel anytime with `ai cancel {self.record.task_id}`"
        history = self._history[-6:]
        details = [f"> {_render_bar(step, total)} · {TIME} `{elapsed_s:.1f}s`", *history]
        if failed:
            return create_error_box(
                f"{title} · {stage.capitalize()}",
                detail,
                sections=details,
                footer=footer,
                timeout=None,
            )
        if finished:
            return create_success_box(
                f"{title} · {stage.capitalize()}",
                detail,
                sections=details,
                footer=footer,
                timeout=None,
            )
        return create_processing_box(
            title,
            f"**{stage.capitalize()}** — {detail}",
            step=step,
            total_steps=total,
            elapsed=f"{elapsed_s:.1f}s",
            details=history,
            footer=footer,
            timeout=None,
        )

    async def update(self, stage: str, detail: str, step: int, total: int, force: bool = False) -> None:
        self.record.current_step = step
        self.record.total_steps = total
        self.record.status_message = detail
        if stage == "planning":
            self.record.state = TaskState.PLANNING
        elif stage in ("validating", "verifying"):
            self.record.state = TaskState.VERIFYING
        else:
            self.record.state = TaskState.RUNNING

        entry = f"{ZARROW} Step `{step}/{total}`: {detail}"
        if not self._history or self._history[-1] != entry:
            self._history.append(entry)

        if self.message is None:
            return
        now = time.monotonic()
        if not force and (now - self._last_edit_monotonic) < self.min_edit_interval:
            return
        self._last_edit_monotonic = now
        try:
            view = self.build_view(stage, detail, step, total)
            # A message edited into LayoutView mode must explicitly clear legacy
            # message fields according to discord.py's Components V2 edit contract.
            await self.message.edit(content=None, embeds=[], attachments=[], view=view)
        except discord.HTTPException:
            # Progress updates are best-effort; a later forced/final update can still land.
            pass


class V3PaginatedEmbedView(discord.ui.View):
    """Paginated Discord embed viewer for long AI V3 code, research, or GitHub reports."""

    def __init__(self, embeds: List[discord.Embed], requester_id: int, timeout: float = 300.0):
        super().__init__(timeout=timeout)
        self.embeds = embeds
        self.requester_id = requester_id
        self.page = 0
        self.message: Optional[discord.Message] = None
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        total = len(self.embeds)
        self.prev_button.disabled = self.page <= 0
        self.next_button.disabled = self.page >= total - 1
        self.page_indicator.label = f"Page {self.page + 1}/{total}"

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(ZBACK))
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message(f"{CROSS} Only the requester can navigate pages.", ephemeral=True)
            return
        self.page = max(0, self.page - 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.embeds[self.page], view=self)

    @discord.ui.button(label="Page 1/1", style=discord.ButtonStyle.secondary, disabled=True)
    async def page_indicator(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer()

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(ZARROW))
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message(f"{CROSS} Only the requester can navigate pages.", ephemeral=True)
            return
        self.page = min(len(self.embeds) - 1, self.page + 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.embeds[self.page], view=self)

    @discord.ui.button(label="Dismiss", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(DELETE_ALT1))
    async def dismiss_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message(f"{CROSS} Only the requester can dismiss this.", ephemeral=True)
            return
        try:
            await interaction.response.defer()
            if interaction.message:
                await interaction.message.delete()
        except Exception:
            pass
        self.stop()


class V3CodeActionView(discord.ui.View):
    """Interactive buttons for AI V3 generated code: Run in Docker Sandbox, Save to Memory, Dismiss."""

    def __init__(
        self,
        requester_id: int,
        language: str,
        code: str,
        filename: str,
        on_run_sandbox: Optional[Callable[[discord.Interaction, str, str, str], Awaitable[None]]] = None,
        on_save_memory: Optional[Callable[[discord.Interaction], Awaitable[None]]] = None,
        timeout: float = 300.0,
    ):
        super().__init__(timeout=timeout)
        self.requester_id = requester_id
        self.language = language
        self.code = code
        self.filename = filename
        self.on_run_sandbox = on_run_sandbox
        self.on_save_memory = on_save_memory

        if not self.on_run_sandbox or language.lower() not in ("python", "py", "javascript", "js", "node", "nodejs"):
            self.remove_item(self.run_button)
        if not self.on_save_memory:
            self.remove_item(self.save_button)

    @discord.ui.button(label="Run in Sandbox", style=discord.ButtonStyle.success, emoji=_partial_emoji(ZROCKET))
    async def run_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message(f"{CROSS} Only the requester can run this code.", ephemeral=True)
            return
        if self.on_run_sandbox:
            await self.on_run_sandbox(interaction, self.language, self.code, self.filename)

    @discord.ui.button(label="Save to Project Memory", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(SYSTEM))
    async def save_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message(f"{CROSS} Only the requester can save this.", ephemeral=True)
            return
        button.disabled = True
        button.label = "Saved"
        if self.on_save_memory:
            await self.on_save_memory(interaction)

    @discord.ui.button(label="Dismiss", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(DELETE_ALT1))
    async def dismiss_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message(f"{CROSS} Only the requester can dismiss this.", ephemeral=True)
            return
        try:
            await interaction.response.defer()
            if interaction.message:
                await interaction.message.delete()
        except Exception:
            pass
        self.stop()


class _ProjectFileSelect(discord.ui.Select):
    """Dropdown allowing users to preview any generated file inside Discord without unzipping first."""

    def __init__(self, files: List[object]):
        self._file_map = {}
        options: List[discord.SelectOption] = []
        for idx, gf in enumerate(files[:25]):
            path = str(getattr(gf, "path", f"file_{idx}"))
            size = int(getattr(gf, "size_bytes", 0))
            size_txt = f"{size / 1024:.1f} KB" if size >= 1024 else f"{size} B"
            key = str(idx)
            self._file_map[key] = gf
            options.append(
                discord.SelectOption(
                    label=path[:100],
                    value=key,
                    description=f"Preview file ({size_txt})"[:100],
                    emoji=_partial_emoji(CODEBASE),
                )
            )
        super().__init__(
            placeholder="Inspect any generated file...",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        gf = self._file_map.get(self.values[0])
        if gf is None:
            await interaction.response.send_message(f"{CROSS} File not found.", ephemeral=True)
            return
        path = str(getattr(gf, "path", "file.txt"))
        content = str(getattr(gf, "content", ""))
        ext = path.rsplit(".", 1)[-1].lower() if "." in path else "txt"
        lang_map = {"py": "python", "js": "javascript", "ts": "typescript", "yml": "yaml", "sh": "bash", "md": "markdown"}
        lang = lang_map.get(ext, ext)

        if len(content) <= 3500:
            embed = discord.Embed(
                title=f"{CODEBASE} `{path}`",
                description=f"```{lang}\n{content[:3600]}\n```",
                color=0x5865F2,
            )
            embed.set_footer(text=f"{len(content.encode('utf-8')):,} bytes • Xypher AI V4 File Preview")
            await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            snippet = content[:1800]
            embed = discord.Embed(
                title=f"{CODEBASE} `{path}` (Preview + Full File Attached)",
                description=f"```{lang}\n{snippet}\n... (truncated — full file attached below)\n```",
                color=0x5865F2,
            )
            fname = path.rsplit("/", 1)[-1]
            dfile = discord.File(io.BytesIO(content.encode("utf-8")), filename=fname)
            await interaction.response.send_message(embed=embed, file=dfile, ephemeral=True)


class ProjectDeliveryView(discord.ui.View):
    """
    Interactive delivery bar for `/ai zip` and `/ai create` projects:
    - Inspect any generated file right inside Discord (dropdown menu)
    - One-click `Download ZIP` button (re-delivers fresh `.zip` attachment ephemerally anytime)
    - `Dismiss` button
    """

    def __init__(
        self,
        requester_id: int,
        attachments: List[GeneratedAttachment],
        generated_files: Optional[List[object]] = None,
        timeout: float = 600.0,
    ):
        super().__init__(timeout=timeout)
        self.requester_id = requester_id
        self.attachments = list(attachments or [])
        self.generated_files = list(generated_files or [])

        if self.generated_files:
            self.add_item(_ProjectFileSelect(self.generated_files))
        if not self.attachments:
            self.remove_item(self.download_zip_button)
        else:
            zip_att = next((a for a in self.attachments if a.filename.lower().endswith(".zip")), None)
            if zip_att is not None:
                self.download_zip_button.label = f"Download ZIP ({zip_att.size_bytes / 1024:.1f} KB)"[:80]
            else:
                self.download_zip_button.label = f"Download Files ({len(self.attachments)})"

    @discord.ui.button(label="Download ZIP", style=discord.ButtonStyle.success, emoji=_partial_emoji(ZROCKET))
    async def download_zip_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not self.attachments:
            await interaction.response.send_message(f"{CROSS} No ZIP archive available.", ephemeral=True)
            return
        files = attachments_to_discord_files(self.attachments[:10])
        names = ", ".join(f"`{a.filename}`" for a in self.attachments[:5])
        await interaction.response.send_message(
            content=f"{TICK} Here is your downloadable project archive: {names}",
            files=files,
            ephemeral=True,
        )

    @discord.ui.button(label="Dismiss", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(DELETE_ALT1))
    async def dismiss_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message(f"{CROSS} Only the requester can dismiss this.", ephemeral=True)
            return
        try:
            await interaction.response.defer()
            if interaction.message:
                await interaction.message.delete()
        except Exception:
            pass
        self.stop()


class ProjectDeliveryLayoutView(V2PagedOutputView):
    """Components V2 project-result card with file preview and retained downloads."""

    def __init__(
        self,
        requester_id: int,
        attachments: List[GeneratedAttachment],
        generated_files: Optional[List[object]] = None,
        *,
        title: str = "Project ready",
        full_text: str = "Your generated project is ready.",
        accent_color: int = 0x57F287,
        footer: str = "",
        timeout: float = 600.0,
    ):
        from utils.cv2 import add_action_rows

        super().__init__(
            title=title,
            full_text=full_text,
            requester_id=requester_id,
            attachments=attachments,
            accent_color=accent_color,
            footer=footer,
            timeout=timeout,
        )
        self.generated_files = list(generated_files or [])
        self._file_select: Optional[discord.ui.Select] = None
        if self.generated_files:
            options = []
            for index, generated in enumerate(self.generated_files[:25]):
                path = str(getattr(generated, "path", f"file_{index}"))
                size = max(0, int(getattr(generated, "size_bytes", 0)))
                size_text = f"{size / 1024:.1f} KB" if size >= 1024 else f"{size} B"
                options.append(
                    discord.SelectOption(
                        label=path[:100],
                        value=str(index),
                        description=f"Preview file · {size_text}"[:100],
                        emoji=_partial_emoji(CODEBASE),
                    )
                )
            self._file_select = discord.ui.Select(
                placeholder="Inspect a generated project file…",
                min_values=1,
                max_values=1,
                options=options,
                custom_id=f"{self._custom_id_prefix}:project-file",
            )
            self._file_select.callback = self._preview_file
            add_action_rows(self.container, [self._file_select])

    async def _preview_file(self, interaction: discord.Interaction) -> None:
        from utils.cv2 import create_info_box

        if interaction.user.id != self.requester_id:
            from utils.cv2 import create_warning_box

            await interaction.response.send_message(
                view=create_warning_box("Not allowed", "Only the requester can preview project files."),
                ephemeral=True,
            )
            return
        try:
            index = int(self._file_select.values[0]) if self._file_select else -1
            generated = self.generated_files[index]
        except (ValueError, IndexError, TypeError):
            from utils.cv2 import create_warning_box

            await interaction.response.send_message(
                view=create_warning_box("File unavailable", "That generated file could not be found."),
                ephemeral=True,
            )
            return
        path = str(getattr(generated, "path", "file.txt"))
        content = str(getattr(generated, "content", ""))
        extension = path.rsplit(".", 1)[-1].lower() if "." in path else "txt"
        language = {
            "py": "python", "js": "javascript", "ts": "typescript", "tsx": "tsx",
            "html": "html", "css": "css", "json": "json", "yml": "yaml", "yaml": "yaml",
            "sh": "bash", "md": "markdown", "sql": "sql", "rs": "rust", "go": "go",
        }.get(extension, extension)
        preview = content if len(content) <= 3000 else content[:2800] + "\n… preview shortened; the complete file is attached."
        view = create_info_box(f"Project file · {path[:160]}", f"```{language}\n{preview}\n```", timeout=180.0)
        if len(content) <= 3000:
            await interaction.response.send_message(view=view, ephemeral=True)
            return
        file_name = path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1][:120] or "project_file.txt"
        output_file = discord.File(io.BytesIO(content.encode("utf-8")), filename=file_name)
        await interaction.response.send_message(view=view, file=output_file, ephemeral=True)
