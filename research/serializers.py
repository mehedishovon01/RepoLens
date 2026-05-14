from rest_framework import serializers

from .models import Finding, Repository, ResearchSession, ToolCall


class ResearchRequestSerializer(serializers.Serializer):
    repo_url = serializers.URLField()
    question = serializers.CharField()


class RepositorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Repository
        fields = ["id", "url", "name", "local_path", "created_at"]


class ToolCallSerializer(serializers.ModelSerializer):
    class Meta:
        model = ToolCall
        fields = ["id", "tool_name", "arguments", "response", "created_at"]


class FindingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Finding
        fields = ["id", "file_path", "note", "line_start", "line_end"]


class ResearchSessionListSerializer(serializers.ModelSerializer):
    repository = RepositorySerializer(read_only=True)

    class Meta:
        model = ResearchSession
        fields = ["id", "repository", "question", "final_answer", "created_at"]


class ResearchSessionDetailSerializer(serializers.ModelSerializer):
    repository = RepositorySerializer(read_only=True)
    tool_calls = ToolCallSerializer(many=True, read_only=True)
    findings = FindingSerializer(many=True, read_only=True)

    class Meta:
        model = ResearchSession
        fields = [
            "id",
            "repository",
            "question",
            "final_answer",
            "created_at",
            "tool_calls",
            "findings",
        ]
