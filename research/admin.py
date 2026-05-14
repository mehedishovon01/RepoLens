from django.contrib import admin
from .models import Finding, Repository, ResearchSession, ToolCall


@admin.register(Repository)
class RepositoryAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "url", "local_path", "last_analyzed_at", "created_at")
    search_fields = ("name", "url", "owner")


class ToolCallInline(admin.TabularInline):
    model = ToolCall
    extra = 0
    readonly_fields = ("tool_name", "arguments", "response", "sequence", "error", "created_at")
    can_delete = False


class FindingInline(admin.TabularInline):
    model = Finding
    extra = 0
    fields = (
        "tool_call",
        "file_path",
        "function_name",
        "line_start",
        "line_end",
        "note",
        "relevance",
        "created_at",
    )
    readonly_fields = ("tool_call", "function_name", "created_at")


@admin.register(ResearchSession)
class ResearchSessionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "repository",
        "status",
        "prompt_tokens",
        "completion_tokens",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = ("question", "final_answer", "repository__url")
    inlines = [FindingInline, ToolCallInline]


@admin.register(ToolCall)
class ToolCallAdmin(admin.ModelAdmin):
    list_display = ("sequence", "tool_name", "session", "created_at")
    list_filter = ("tool_name",)
    search_fields = ("tool_name", "session__id")


@admin.register(Finding)
class FindingAdmin(admin.ModelAdmin):
    list_display = ("session", "tool_call", "file_path", "function_name", "line_start", "line_end", "relevance")
    search_fields = ("file_path", "note", "function_name")
