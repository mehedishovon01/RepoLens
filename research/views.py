from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from .agent.agent import run_research_agent
from .services.repo_service import clone_repo
from .models import ResearchSession
from .serializers import (
    ResearchRequestSerializer,
    ResearchSessionDetailSerializer,
    ResearchSessionListSerializer,
)


class ResearchCreateView(generics.GenericAPIView):
    serializer_class = ResearchRequestSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            repository = clone_repo(serializer.validated_data["repo_url"])
        except Exception as exc:
            raise ValidationError({"repo_url": str(exc)}) from exc

        session = ResearchSession.objects.create(
            repository=repository,
            question=serializer.validated_data["question"],
        )
        run_research_agent(session)
        return Response(
            ResearchSessionDetailSerializer(session).data,
            status=status.HTTP_201_CREATED
        )


class ResearchSessionListView(generics.ListAPIView):
    queryset = ResearchSession.objects.select_related("repository").all()
    serializer_class = ResearchSessionListSerializer


class ResearchSessionDetailView(generics.RetrieveAPIView):
    queryset = ResearchSession.objects.select_related("repository").prefetch_related("tool_calls", "findings")
    serializer_class = ResearchSessionDetailSerializer
