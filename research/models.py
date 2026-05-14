from django.db import models


class Repository(models.Model):
    url = models.URLField(unique=True)
    name = models.CharField(max_length=255)
    local_path = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "repositories"

    def __str__(self):
        return self.name


class ResearchSession(models.Model):
    repository = models.ForeignKey(Repository, on_delete=models.CASCADE, related_name="sessions")
    question = models.TextField()
    final_answer = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.repository.name}: {self.question[:80]}"


class ToolCall(models.Model):
    session = models.ForeignKey(ResearchSession, on_delete=models.CASCADE, related_name="tool_calls")
    tool_name = models.CharField(max_length=100)
    arguments = models.JSONField(default=dict)
    response = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.tool_name} for session {self.session_id}"


class Finding(models.Model):
    session = models.ForeignKey(ResearchSession, on_delete=models.CASCADE, related_name="findings")
    file_path = models.TextField()
    note = models.TextField()
    line_start = models.PositiveIntegerField(null=True, blank=True)
    line_end = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["file_path", "line_start"]

    def __str__(self):
        return f"{self.file_path}:{self.line_start or ''}"
