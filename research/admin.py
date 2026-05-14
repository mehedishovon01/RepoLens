from django.contrib import admin
from .models import Finding, Repository, ResearchSession, ToolCall


@admin.register(Repository)
class RepositoryAdmin(admin.ModelAdmin):
    list_display = ("name", "url", "local_path", "created_at")
    search_fields = ("name", "url")


class ToolCallInline(admin.TabularInline):
    model = ToolCall
    extra = 0
    readonly_fields = ("tool_name", "arguments", "response", "created_at")
    can_delete = False


class FindingInline(admin.TabularInline):
    model = Finding
    extra = 0


@admin.register(ResearchSession)
class ResearchSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "repository", "created_at")
    search_fields = ("question", "final_answer", "repository__url")
    inlines = [FindingInline, ToolCallInline]


@admin.register(ToolCall)
class ToolCallAdmin(admin.ModelAdmin):
    list_display = ("tool_name", "session", "created_at")
    list_filter = ("tool_name",)


@admin.register(Finding)
class FindingAdmin(admin.ModelAdmin):
    list_display = ("session", "file_path", "line_start", "line_end")
    search_fields = ("file_path", "note")
