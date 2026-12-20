"""
SQLAlchemy Declarative Models — SCAFFOLD
=========================================
All models inherit from SQLAlchemyBase (declarative base).
Alembic env.py imports this module to populate target_metadata for
autogeneration.

Import order matters:
  1. Base (declarative base)
  2. Admin models (users, roles, auth_sessions, user_roles)
  3. Audit models (audit_events, liability_events)
  4. Catalog/Price/Standard models (Wave 1 — global reference data)
  5. BIM Core/Chat models (Phase 3 — project-scoped data)
  6. Discipline Runtime models (Phase 4 — discipline runtime tables)
  7. Run/Results/BOQ models (Phase 5 — design runs, results, BOQ)
  8. Drawing/Export/Files models (Phase 6 — drawing, export, files)
  9. Admin Security models (Phase 6 — security events, user consents)
"""

from app.models.base import SQLAlchemyBase
from app.models.admin import User, Role, UserRole, AuthSession, TOTPRecoveryCode  # noqa: F401
from app.models.audit import AuditEvent, LiabilityEvent  # noqa: F401
from app.models.catalog import (  # noqa: F401
    CatalogEntry,
    PriceBook,
    PriceBookItem,
    StandardProfile,
    ValidationRule,
)
from app.models.layout_draft import LayoutDraft  # noqa: F401
from app.models.bim_core import (  # noqa: F401
    Project,
    ProjectMember,
    ProjectSpec,
    BriefMappingRun,
    Assumption,
    MissingInput,
    SignOff,
    Floor,
    Room,
    RoomElement,
    DefaultValue,
    Conversation,
    Message,
    MessageAttachment,
)
from app.models.discipline import (  # noqa: F401
    ElectricalLoad,
    ElectricalCircuit,
    ElectricalCircuitLoad,
    PlumbingFixture,
    PlumbingSegment,
    StructuralElement,
    SolarComponent,
)
from app.models.run_results import (  # noqa: F401
    DesignRun,
    CalcResult,
    ValidationResult,
    DesignArtifact,
    BOQItem,
    QuantityTrace,
)
from app.models.drawing_export import (  # noqa: F401
    DrawingLayer,
    DrawingObject,
    ProjectFile,
    Export,
    DocumentChunk,
)
from app.models.admin_security import (  # noqa: F401
    SecurityEvent,
    UserConsent,
)
from app.models.ops_security import (  # noqa: F401
    AllowedOrigin,
    ApprovalRequest,
    CSRFToken,
    JobQueueEntry,
    RateLimitBucket,
    RateLimitEvent,
    RealtimeConnection,
    ReviewTask,
    UploadPolicy,
)
from app.models.ai_governance import (  # noqa: F401
    AiRequestLog,
    AiTokenUsage,
    EditQuotaState,
)
from app.models.rag import RagSource, RagChunk, RagRetrievalLog  # noqa: F401
from app.models.geometry_runtime import (  # noqa: F401
    RoomBoundaryVertex,
    WallSegment,
    Opening,
    ElectricalDevicePlacement,
    PlumbingFixturePlacement,
    PipeRoute,
    SiteBoundaryVertex,
    RoofPlane,
    RoofPlaneBoundaryVertex,
    StructuralGrid,
    StructuralColumn,
    Footing,
    SectionLineORM,
    GradeBeamORM,
    StairShaft,
    RiserZone,
    RouteVertex,
)

__all__ = [
    "SQLAlchemyBase",
    "User",
    "Role",
    "UserRole",
    "AuthSession",
    "TOTPRecoveryCode",
    "AuditEvent",
    "LiabilityEvent",
    "CatalogEntry",
    "PriceBook",
    "PriceBookItem",
    "StandardProfile",
    "ValidationRule",
    "Project",
    "ProjectMember",
    "ProjectSpec",
    "BriefMappingRun",
    "Assumption",
    "MissingInput",
    "SignOff",
    "Floor",
    "Room",
    "RoomElement",
    "DefaultValue",
    "Conversation",
    "Message",
    "MessageAttachment",
    "ElectricalLoad",
    "ElectricalCircuit",
    "ElectricalCircuitLoad",
    "PlumbingFixture",
    "PlumbingSegment",
    "StructuralElement",
    "SolarComponent",
    "DesignRun",
    "LayoutDraft",
    "CalcResult",
    "ValidationResult",
    "DesignArtifact",
    "BOQItem",
    "QuantityTrace",
    "DrawingLayer",
    "DrawingObject",
    "ProjectFile",
    "Export",
    "DocumentChunk",
    "SecurityEvent",
    "UserConsent",
    "AllowedOrigin",
    "ApprovalRequest",
    "CSRFToken",
    "JobQueueEntry",
    "RateLimitBucket",
    "RateLimitEvent",
    "RealtimeConnection",
    "ReviewTask",
    "UploadPolicy",
    "AiRequestLog",
    "AiTokenUsage",
    "EditQuotaState",
    "RagSource",
    "RagChunk",
    "RagRetrievalLog",
    "RoomBoundaryVertex",
    "WallSegment",
    "Opening",
    "ElectricalDevicePlacement",
    "PlumbingFixturePlacement",
    "PipeRoute",
    "SiteBoundaryVertex",
    "RoofPlane",
    "RoofPlaneBoundaryVertex",
    "StructuralGrid",
    "StructuralColumn",
    "Footing",
    "SectionLineORM",
    "GradeBeamORM",
    "StairShaft",
    "RiserZone",
    "RouteVertex",
]
