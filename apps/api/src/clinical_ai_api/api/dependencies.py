from typing import Annotated
from uuid import uuid4

from clinical_ai_agents import AgentWorkflowOrchestrator, SafetyAwareClinicalWorkflowRunner
from clinical_ai_platform.cache import CacheService, get_redis
from clinical_ai_platform.cache.redis import RedisClient
from clinical_ai_platform.core.config import Settings, get_settings
from clinical_ai_platform.db import get_engine, get_session
from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from clinical_ai_api.core.agent_container import AgentContainer
from clinical_ai_api.services.evaluation import EvaluationService
from clinical_ai_api.services.health import HealthService
from clinical_ai_api.services.patients import PatientService
from clinical_ai_api.services.safety import SafetyService
from clinical_ai_api.services.workflows import EvidenceGroundingWorkflowService


def get_app_settings() -> Settings:
    return get_settings()


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
AsyncSessionDep = Annotated[AsyncSession, Depends(get_session)]
AsyncEngineDep = Annotated[AsyncEngine, Depends(get_engine)]
RedisDep = Annotated[RedisClient, Depends(get_redis)]


async def get_request_id(
    request: Request,
    x_request_id: Annotated[str | None, Header()] = None,
) -> str:
    state_request_id = getattr(request.state, "request_id", None)
    return state_request_id or x_request_id or str(uuid4())


RequestIdDep = Annotated[str, Depends(get_request_id)]


def get_agent_container(request: Request) -> AgentContainer:
    container: AgentContainer | None = getattr(request.app.state, "agent_container", None)
    if container is None:
        raise RuntimeError("AgentContainer has not been initialized.")
    return container


AgentContainerDep = Annotated[AgentContainer, Depends(get_agent_container)]


def get_safety_aware_runner(container: AgentContainerDep) -> SafetyAwareClinicalWorkflowRunner:
    return container.safety_aware_runner


def get_workflow_orchestrator(container: AgentContainerDep) -> AgentWorkflowOrchestrator:
    return container.orchestrator


SafetyAwareRunnerDep = Annotated[
    SafetyAwareClinicalWorkflowRunner, Depends(get_safety_aware_runner)
]
WorkflowOrchestratorDep = Annotated[AgentWorkflowOrchestrator, Depends(get_workflow_orchestrator)]


async def get_cache_service(settings: SettingsDep, redis: RedisDep) -> CacheService:
    return CacheService(redis=redis, key_prefix=settings.redis.key_prefix)


async def get_health_service(
    settings: SettingsDep,
    engine: AsyncEngineDep,
    redis: RedisDep,
) -> HealthService:
    return HealthService(settings=settings, engine=engine, redis=redis)


async def get_patient_service(session: AsyncSessionDep) -> PatientService:
    return PatientService(session=session)


async def get_safety_service(session: AsyncSessionDep) -> SafetyService:
    return SafetyService(session=session)


async def get_evaluation_service(session: AsyncSessionDep) -> EvaluationService:
    return EvaluationService(session=session)


async def get_workflow_service(
    session: AsyncSessionDep,
    container: AgentContainerDep,
    settings: SettingsDep,
) -> EvidenceGroundingWorkflowService:
    return EvidenceGroundingWorkflowService(
        session=session,
        runner=container.safety_aware_runner,
        agents_enabled=container.agents_enabled,
        retrieval_mode=container.retrieval_mode,
        persist_workflows=settings.agents.persist_workflows,
    )


HealthServiceDep = Annotated[HealthService, Depends(get_health_service)]
CacheServiceDep = Annotated[CacheService, Depends(get_cache_service)]
PatientServiceDep = Annotated[PatientService, Depends(get_patient_service)]
SafetyServiceDep = Annotated[SafetyService, Depends(get_safety_service)]
EvaluationServiceDep = Annotated[EvaluationService, Depends(get_evaluation_service)]
WorkflowServiceDep = Annotated[EvidenceGroundingWorkflowService, Depends(get_workflow_service)]
