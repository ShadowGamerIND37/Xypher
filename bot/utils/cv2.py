"""Reusable builders for Discord's native Components V2 message layouts.

TextDisplay components keep Discord Markdown (bold/italic/code/links/mentions) intact;
LayoutView is responsible for the Components V2 message flag when sent through discord.py.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

import discord
from discord import ui

from .emoji import CROSS, INFO, LOADING, TICK, ZWARNING


MAX_TEXT_DISPLAY_LENGTH = 4_000
MAX_CONTAINER_CHILDREN = 10
MAX_LAYOUT_COMPONENTS = 40

SUCCESS_COLOR = 0x57F287
ERROR_COLOR = 0xED4245
WARNING_COLOR = 0xFEE75C
INFO_COLOR = 0x5865F2
PROCESSING_COLOR = 0x5865F2

_STATUS_STYLES = {
    "success": (TICK, SUCCESS_COLOR),
    "error": (CROSS, ERROR_COLOR),
    "warning": (ZWARNING, WARNING_COLOR),
    "info": (INFO, INFO_COLOR),
    "processing": (LOADING, PROCESSING_COLOR),
}


def _split_text(text: str, limit: int = MAX_TEXT_DISPLAY_LENGTH) -> list[str]:
    """Split text at a nearby line/word boundary without dropping any characters."""
    if not text:
        return [""]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        newline = remaining.rfind("\n", 0, limit + 1)
        space = remaining.rfind(" ", 0, limit + 1)
        boundary = max(newline, space)
        if boundary < int(limit * 0.6):
            boundary = limit
        else:
            # Keep the separator on the previous component so concatenating the
            # components reproduces the source exactly.
            boundary += 1
        chunks.append(remaining[:boundary])
        remaining = remaining[boundary:]
    if remaining:
        chunks.append(remaining)
    return chunks


def _expand_items(items: Iterable[Any]) -> list[ui.Item[Any]]:
    """Convert text to TextDisplay and split oversized TextDisplays safely."""
    expanded: list[ui.Item[Any]] = []
    for item in items:
        if isinstance(item, str):
            expanded.extend(ui.TextDisplay(chunk) for chunk in _split_text(item))
        elif isinstance(item, ui.TextDisplay) and len(item.content) > MAX_TEXT_DISPLAY_LENGTH:
            expanded.extend(ui.TextDisplay(chunk) for chunk in _split_text(item.content))
        elif isinstance(item, ui.Item):
            expanded.append(item)
        else:
            raise TypeError(f"Expected a Discord UI Item or string, got {type(item).__name__}.")
    return expanded


def _component_weight(item: ui.Item[Any]) -> int:
    """Count nested components for the 40-component per-message Discord limit."""
    children = getattr(item, "children", None)
    if children:
        return 1 + sum(_component_weight(child) for child in children)
    return 1


def create_container(
    *items: ui.Item[Any] | str,
    accent_color: discord.Colour | int | None = None,
    spoiler: bool = False,
) -> ui.Container[Any]:
    """Create one native container; text is converted to TextDisplay components.

    A Discord Container supports at most ten immediate children. Use
    :func:`add_container_groups` or :func:`create_layout_view` when a layout has
    more sections so it can be split into multiple valid containers.
    """
    children = _expand_items(items)
    if not children:
        children = [ui.TextDisplay("\u200b")]
    if len(children) > MAX_CONTAINER_CHILDREN:
        raise ValueError(
            f"A Components V2 Container can contain at most {MAX_CONTAINER_CHILDREN} children; "
            f"received {len(children)}. Use create_layout_view() for long layouts."
        )
    return ui.Container(*children, accent_color=accent_color, spoiler=spoiler)


def add_container_groups(
    view: ui.LayoutView,
    items: Iterable[ui.Item[Any] | str],
    *,
    accent_color: discord.Colour | int | None = None,
) -> list[ui.Container[Any]]:
    """Add one or more Containers to ``view``, respecting Discord's component limits."""
    children = _expand_items(items)
    if not children:
        children = [ui.TextDisplay("\u200b")]

    containers: list[ui.Container[Any]] = []
    for start in range(0, len(children), MAX_CONTAINER_CHILDREN):
        group = children[start : start + MAX_CONTAINER_CHILDREN]
        container = create_container(*group, accent_color=accent_color)
        if sum(_component_weight(item) for item in view.children) + _component_weight(container) > MAX_LAYOUT_COMPONENTS:
            raise ValueError(
                f"A Components V2 message can contain at most {MAX_LAYOUT_COMPONENTS} total components."
            )
        view.add_item(container)
        containers.append(container)
    return containers


def create_layout_view(
    *items: ui.Item[Any] | str,
    accent_color: discord.Colour | int | None = None,
    timeout: float | None = 180.0,
) -> ui.LayoutView:
    """Create a send-ready LayoutView containing one or more native Containers."""
    view = ui.LayoutView(timeout=timeout)
    add_container_groups(view, items, accent_color=accent_color)
    return view


def build_container(
    *items: ui.Item[Any] | str,
    accent_color: discord.Colour | int | None = None,
) -> ui.Container[Any]:
    """Backward-compatible alias for :func:`create_container`."""
    return create_container(*items, accent_color=accent_color)


def _status_view(
    status: str,
    title: str,
    message: str = "",
    *,
    sections: Sequence[str] = (),
    footer: str | None = None,
    accent_color: discord.Colour | int | None = None,
    timeout: float | None = 180.0,
) -> ui.LayoutView:
    icon, default_color = _STATUS_STYLES[status]
    parts: list[ui.Item[Any] | str] = [ui.TextDisplay(f"## {icon} {title[:240]}")]
    if message:
        parts.extend((ui.Separator(visible=True), ui.TextDisplay(message)))
    for section in sections:
        if section:
            parts.extend((ui.Separator(visible=True), ui.TextDisplay(str(section))))
    if footer:
        parts.extend((ui.Separator(visible=True), ui.TextDisplay(f"-# {footer}")))

    view = ui.LayoutView(timeout=timeout)
    view.containers = add_container_groups(
        view,
        parts,
        accent_color=default_color if accent_color is None else accent_color,
    )
    view.container = view.containers[0]
    view.status = status
    return view


def create_success_box(
    title: str = "Success",
    message: str = "",
    *,
    sections: Sequence[str] = (),
    footer: str | None = None,
    accent_color: discord.Colour | int | None = None,
    timeout: float | None = 180.0,
) -> ui.LayoutView:
    """Build a green Components V2 success card."""
    return _status_view(
        "success", title, message, sections=sections, footer=footer,
        accent_color=accent_color, timeout=timeout,
    )


def create_error_box(
    title: str = "Something went wrong",
    message: str = "",
    *,
    sections: Sequence[str] = (),
    footer: str | None = None,
    accent_color: discord.Colour | int | None = None,
    timeout: float | None = 180.0,
) -> ui.LayoutView:
    """Build a red Components V2 error card."""
    return _status_view(
        "error", title, message, sections=sections, footer=footer,
        accent_color=accent_color, timeout=timeout,
    )


def create_warning_box(
    title: str = "Warning",
    message: str = "",
    *,
    sections: Sequence[str] = (),
    footer: str | None = None,
    accent_color: discord.Colour | int | None = None,
    timeout: float | None = 180.0,
) -> ui.LayoutView:
    """Build an amber Components V2 warning card."""
    return _status_view(
        "warning", title, message, sections=sections, footer=footer,
        accent_color=accent_color, timeout=timeout,
    )


def create_info_box(
    title: str = "Information",
    message: str = "",
    *,
    sections: Sequence[str] = (),
    footer: str | None = None,
    accent_color: discord.Colour | int | None = None,
    timeout: float | None = 180.0,
) -> ui.LayoutView:
    """Build a blue Components V2 information card."""
    return _status_view(
        "info", title, message, sections=sections, footer=footer,
        accent_color=accent_color, timeout=timeout,
    )


def create_processing_box(
    title: str = "Working on it",
    message: str = "",
    *,
    progress_percent: float | None = None,
    step: int | None = None,
    total_steps: int | None = None,
    elapsed: str | None = None,
    details: Sequence[str] = (),
    footer: str | None = None,
    accent_color: discord.Colour | int | None = None,
    timeout: float | None = 180.0,
) -> ui.LayoutView:
    """Build a reusable processing/task card with a bounded progress bar."""
    sections: list[str] = []
    if step is not None and total_steps is not None and total_steps > 0:
        step = max(0, min(int(step), int(total_steps)))
        progress_percent = step / int(total_steps) * 100
        sections.append(f"**Step {step}/{int(total_steps)}**")
    if progress_percent is not None:
        percent = max(0, min(100, int(round(progress_percent))))
        filled = round(percent / 10)
        sections.append(f"`{'█' * filled}{'░' * (10 - filled)}` **{percent}%**")
    if elapsed:
        sections.append(f"Elapsed: `{elapsed}`")
    sections.extend(str(detail) for detail in details if detail)
    return _status_view(
        "processing", title, message, sections=sections, footer=footer,
        accent_color=accent_color, timeout=timeout,
    )


def create_task_status(
    title: str,
    status: str,
    message: str,
    *,
    step: int | None = None,
    total_steps: int | None = None,
    elapsed: str | None = None,
    details: Sequence[str] = (),
    footer: str | None = None,
    timeout: float | None = 180.0,
) -> ui.LayoutView:
    """Build a Components V2 status card for a processing, finished, or failed task."""
    state = (status or "processing").strip().lower()
    if state in {"completed", "success", "done"}:
        return create_success_box(
            title, message, sections=details, footer=footer, timeout=timeout,
        )
    if state in {"failed", "error"}:
        return create_error_box(
            title, message, sections=details, footer=footer, timeout=timeout,
        )
    if state in {"warning", "partial", "needs_attention"}:
        return create_warning_box(
            title, message, sections=details, footer=footer, timeout=timeout,
        )
    return create_processing_box(
        title, message, step=step, total_steps=total_steps, elapsed=elapsed,
        details=details, footer=footer, timeout=timeout,
    )


def add_action_rows(container: ui.Container[Any], components: Sequence[ui.Item[Any]]) -> None:
    """Add buttons/selects to a Container using valid ActionRow groupings."""
    current_row: list[ui.Item[Any]] = []
    rows: list[ui.ActionRow[Any]] = []
    for item in components:
        item_type = getattr(getattr(item, "type", None), "value", None)
        if item_type != 2:
            if current_row:
                rows.append(ui.ActionRow(*current_row))
                current_row = []
            rows.append(ui.ActionRow(item))
        else:
            current_row.append(item)
            if len(current_row) == 5:
                rows.append(ui.ActionRow(*current_row))
                current_row = []
    if current_row:
        rows.append(ui.ActionRow(*current_row))

    if len(container.children) + len(rows) > MAX_CONTAINER_CHILDREN:
        raise ValueError(
            f"Action rows exceed the {MAX_CONTAINER_CHILDREN}-child Container limit; "
            "add another Container to the LayoutView."
        )
    for row in rows:
        container.add_item(row)


class ConfirmationLayoutView(ui.LayoutView):
    """Reusable native Components V2 confirmation card with explicit button callbacks."""

    def __init__(
        self,
        title: str,
        message: str,
        *,
        requester_id: int,
        on_confirm: Any,
        on_cancel: Any,
        confirm_label: str = "Confirm",
        cancel_label: str = "Cancel",
        accent_color: discord.Colour | int = WARNING_COLOR,
        timeout: float = 30.0,
        footer: str | None = None,
    ) -> None:
        super().__init__(timeout=timeout)
        self.requester_id = requester_id
        self.on_confirm = on_confirm
        self.on_cancel = on_cancel
        self.message = None
        parts: list[ui.Item[Any] | str] = [
            ui.TextDisplay(f"## {ZWARNING} {title[:230]}"),
            ui.Separator(visible=True),
            ui.TextDisplay(message),
        ]
        if footer:
            parts.extend((ui.Separator(visible=True), ui.TextDisplay(f"-# {footer}")))
        container = create_container(*parts, accent_color=accent_color)
        self.container = container
        self.confirm_button = ui.Button(
            label=confirm_label[:80],
            style=discord.ButtonStyle.success,
            emoji=discord.PartialEmoji.from_str(TICK),
            custom_id=f"cv2-confirm:{id(self):x}:yes",
        )
        self.cancel_button = ui.Button(
            label=cancel_label[:80],
            style=discord.ButtonStyle.danger,
            emoji=discord.PartialEmoji.from_str(CROSS),
            custom_id=f"cv2-confirm:{id(self):x}:no",
        )
        self.confirm_button.callback = self._confirm
        self.cancel_button.callback = self._cancel
        add_action_rows(container, [self.confirm_button, self.cancel_button])
        self.add_item(container)

    async def _check_user(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.requester_id:
            return True
        await interaction.response.send_message(
            view=create_warning_box("Not allowed", "Only the person who opened this confirmation can use it."),
            ephemeral=True,
        )
        return False

    async def _confirm(self, interaction: discord.Interaction) -> None:
        if await self._check_user(interaction):
            await self.on_confirm(interaction)

    async def _cancel(self, interaction: discord.Interaction) -> None:
        if await self._check_user(interaction):
            await self.on_cancel(interaction)

    async def on_timeout(self) -> None:
        self.confirm_button.disabled = True
        self.cancel_button.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class CV2(ui.LayoutView):
    """Backward-compatible quick helper: ``CV2(title, section1, section2, ...)``."""

    def __init__(
        self,
        title: str = "",
        *sections: str,
        accent_color: discord.Colour | int | None = None,
        timeout: float | None = None,
    ) -> None:
        super().__init__(timeout=timeout)
        parts: list[ui.Item[Any] | str] = [ui.TextDisplay(f"**{title}**")]
        for section in sections:
            if section:
                parts.extend((ui.Separator(visible=True), ui.TextDisplay(str(section))))
        self.containers = add_container_groups(self, parts, accent_color=accent_color)
        self.container = self.containers[0]


class CV2Embed(CV2):
    """Compatibility builder that renders familiar title/description/fields as V2 text."""

    @classmethod
    def from_embed(cls, embed: discord.Embed, *, timeout: float | None = None) -> CV2Embed:
        """Convert a legacy embed's text fields into a native Components V2 card."""
        colour = getattr(getattr(embed, "color", None), "value", None)
        author_name = getattr(getattr(embed, "author", None), "name", None)
        embed_title = getattr(embed, "title", None)
        author = getattr(embed, "author", None)
        author_url = getattr(author, "url", None)
        author_label = f"[{author_name}]({author_url})" if author_name and author_url else author_name
        description = getattr(embed, "description", None) or ""
        status_source = " ".join(part for part in (embed_title, author_name, description[:240]) if part).lower()
        if any(word in status_source for word in ("error", "denied", "failed", "invalid", "unavailable", "missing")):
            status_emoji = CROSS
        elif any(word in status_source for word in ("warning", "already", "limit", "careful")):
            status_emoji = ZWARNING
        elif any(word in status_source for word in ("success", "added", "removed", "created", "updated", "completed")):
            status_emoji = TICK
        else:
            status_emoji = INFO
        display_title = embed_title or author_label or ""
        if display_title:
            for legacy_marker in ("✅", "✔️", "❌", "⚠️", "ℹ️", "⏳"):
                if display_title.startswith(legacy_marker):
                    display_title = display_title[len(legacy_marker):].lstrip()
                    break
            if not display_title.lstrip().startswith(("<:", "<a:")):
                display_title = f"{status_emoji} {display_title}"
        view = cls(
            display_title,
            description,
            color=colour if colour is not None else INFO_COLOR,
            timeout=timeout,
        )
        view._url = getattr(embed, "url", None) if embed_title else None
        view._author = author_label if embed_title else None
        view._thumbnail_url = (
            getattr(getattr(embed, "thumbnail", None), "url", None)
            or getattr(author, "icon_url", None)
            or getattr(getattr(embed, "footer", None), "icon_url", None)
        )
        view._image_url = getattr(getattr(embed, "image", None), "url", None)
        for field in getattr(embed, "fields", ()):
            view.add_field(field.name, field.value, inline=getattr(field, "inline", False))
        footer = getattr(getattr(embed, "footer", None), "text", None)
        timestamp = getattr(embed, "timestamp", None)
        if timestamp is not None:
            relative_time = discord.utils.format_dt(timestamp, "R")
            footer = f"{footer} • {relative_time}" if footer else f"Updated {relative_time}"
        if footer:
            view.set_footer(text=footer)
        else:
            view._rebuild()
        return view

    def __init__(self, title: str = "", description: str = "", **kwargs: Any) -> None:
        self._title = title
        self._description = description or ""
        self._fields: list[tuple[str, str]] = []
        self._footer: str | None = None
        self._url: str | None = None
        self._author: str | None = None
        self._thumbnail_url: str | None = None
        self._image_url: str | None = None
        self.color = kwargs.get("color", INFO_COLOR)
        super().__init__(title, description, accent_color=self.color, timeout=kwargs.get("timeout"))

    def _rebuild(self) -> None:
        self.clear_items()
        title = f"[{self._title}]({self._url})" if self._url else self._title
        parts: list[ui.Item[Any] | str] = []
        if title:
            parts.append(ui.TextDisplay(f"**{title}**"))
        if self._author:
            parts.append(ui.TextDisplay(f"-# {self._author}"))
        if self._description:
            if parts:
                parts.append(ui.Separator(visible=True))
            parts.append(ui.TextDisplay(self._description))
        if self._thumbnail_url:
            parts.append(ui.Section(ui.TextDisplay("\u200b"), accessory=ui.Thumbnail(self._thumbnail_url)))
        if self._image_url:
            parts.append(ui.MediaGallery(discord.MediaGalleryItem(self._image_url)))
        for name, value in self._fields:
            if parts:
                parts.append(ui.Separator(visible=True))
            parts.append(ui.TextDisplay(f"**{name}**\n{value}"))
        if self._footer:
            if parts:
                parts.append(ui.Separator(visible=True))
            parts.append(ui.TextDisplay(f"-# {self._footer}"))
        if not parts:
            parts.append(ui.TextDisplay("\u200b"))
        self.containers = add_container_groups(self, parts, accent_color=self.color)
        self.container = self.containers[0]

    def add_field(self, name: str, value: Any, inline: bool = False, **kwargs: Any) -> CV2Embed:
        self._fields.append((str(name), str(value)))
        self._rebuild()
        return self

    def set_footer(self, text: str | None = None, icon_url: str | None = None, **kwargs: Any) -> CV2Embed:
        if text:
            self._footer = text
            self._rebuild()
        return self

    def set_thumbnail(self, url: str | None = None, **kwargs: Any) -> CV2Embed:
        self._thumbnail_url = url
        self._rebuild()
        return self

    def set_author(self, name: str | None = None, url: str | None = None, icon_url: str | None = None, **kwargs: Any) -> CV2Embed:
        self._author = f"[{name}]({url})" if name and url else name
        if icon_url:
            self._thumbnail_url = icon_url
        self._rebuild()
        return self

    def set_image(self, url: str | None = None, **kwargs: Any) -> CV2Embed:
        self._image_url = url
        self._rebuild()
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self._title,
            "description": self._description,
            "fields": [{"name": name, "value": value} for name, value in self._fields],
            "footer": {"text": self._footer} if self._footer else None,
        }
