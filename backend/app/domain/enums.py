import enum

class WorkspaceRole(str, enum.Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"

class MeetingStatus(str, enum.Enum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class SubscriptionPlan(str, enum.Enum):
    FREE = "free"
    PRO = "pro"
    BUSINESS = "business"
    ENTERPRISE = "enterprise"

class AssignmentStatus(str, enum.Enum):
    PENDING = "pending"   # queued for the email worker
    SENT = "sent"
    FAILED = "failed"

class SubscriptionStatus(str, enum.Enum):
    ACTIVE = "active"          # paid & current (Free is always active)
    TRIALING = "trialing"
    PAST_DUE = "past_due"      # payment failed, grace period
    CANCELED = "canceled"
    INCOMPLETE = "incomplete"  # checkout started, not yet paid
