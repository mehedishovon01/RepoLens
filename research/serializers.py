from rest_framework import serializers

from .models import Finding, Repository, ResearchSession, ToolCall


class ResearchRequestSerializer(serializers.Serializer):
    repo_url = serializers.URLField()
    question = serializers.CharField()


class RepositorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Repository
        fields = ["id", "url", "name", "owner", "local_path", "last_analyzed_at", "created_at"]


class ToolCallSerializer(serializers.ModelSerializer):
    succeeded = serializers.ReadOnlyField()

    class Meta:
        model = ToolCall
        fields = [
            "id",
            "tool_name",
            "arguments",
            "response",
            "sequence",
            "error",
            "succeeded",
            "created_at",
        ]


class FindingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Finding
        fields = [
            "id",
            "tool_call",
            "file_path",
            "function_name",
            "note",
            "line_start",
            "line_end",
            "relevance",
            "created_at",
        ]


class ResearchSessionListSerializer(serializers.ModelSerializer):
    repository = RepositorySerializer(read_only=True)
    total_tokens = serializers.IntegerField(read_only=True)

    class Meta:
        model = ResearchSession
        fields = [
            "id",
            "repository",
            "question",
            "final_answer",
            "status",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "started_at",
            "completed_at",
            "created_at",
        ]


class ResearchSessionDetailSerializer(serializers.ModelSerializer):
    repository = RepositorySerializer(read_only=True)
    tool_calls = ToolCallSerializer(many=True, read_only=True)
    findings = FindingSerializer(many=True, read_only=True)
    total_tokens = serializers.IntegerField(read_only=True)
    duration_seconds = serializers.FloatField(read_only=True, allow_null=True)

    class Meta:
        model = ResearchSession
        fields = [
            "id",
            "repository",
            "question",
            "final_answer",
            "status",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "duration_seconds",
            "started_at",
            "completed_at",
            "created_at",
            "tool_calls",
            "findings",
        ]
