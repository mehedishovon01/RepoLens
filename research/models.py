from django.db import models


class Repository(models.Model):
    url = models.URLField(unique=True)
    name = models.CharField(max_length=255)
    owner = models.CharField(max_length=255, blank=True)
    local_path = models.TextField(blank=True)
    last_analyzed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "repositories"

    def __str__(self):
        return self.name


class ResearchSession(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    repository = models.ForeignKey(Repository, on_delete=models.CASCADE, related_name="sessions")
    question = models.TextField()
    final_answer = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)

    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.repository.name}: {self.question[:80]}"

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    @property
    def duration_seconds(self) -> float | None:
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None


class ToolCall(models.Model):
    session = models.ForeignKey(ResearchSession, on_delete=models.CASCADE, related_name="tool_calls")
    tool_name = models.CharField(max_length=100)
    arguments = models.JSONField(default=dict)
    response = models.JSONField(default=dict)
    sequence = models.PositiveSmallIntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sequence", "created_at"]

    def __str__(self):
        return f"[{self.sequence}] {self.tool_name} (session {self.session_id})"

    @property
    def succeeded(self) -> bool:
        return not self.error


class Finding(models.Model):
    class Relevance(models.TextChoices):
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    session = models.ForeignKey(ResearchSession, on_delete=models.CASCADE, related_name="findings")
    tool_call = models.ForeignKey(
        ToolCall,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="findings",
    )
    file_path = models.TextField()
    function_name = models.CharField(max_length=255, blank=True)
    line_start = models.PositiveIntegerField(null=True, blank=True)
    line_end = models.PositiveIntegerField(null=True, blank=True)
    note = models.TextField()
    relevance = models.CharField(max_length=10, choices=Relevance.choices, default=Relevance.MEDIUM)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        loc = f":{self.line_start}" if self.line_start else ""
        return f"{self.file_path}{loc}"
