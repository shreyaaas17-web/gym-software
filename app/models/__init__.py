# app/models/__init__.py

# Core authentication
from .users import User
from .auth import Session, OTP, OAuthAccount, PasswordResetToken, AdminInvite

# Gym management
from .gyms import Gym, GymPhoto, GymDocument

# Dietician management
from .dieticians import Dietician, DieticianDocument

# Financial
from .financials import (
    SubscriptionTier,
    Subscription,
    Payment,
    Invoice,
    PaymentReconciliationEvent,
    Payout,
    GymPayoutRequest,
)

# Audit logs
from .audit_logs import AuditLog

# File management
from .files import File

# Notifications & Communication
from .notifications import (
    Notification,
    NotificationRecipient,
    DeviceToken,
    NotificationOutbox,
    NotificationPreference,
)
from .announcements import Announcement, AnnouncementRead
from .messages import Message

# Ratings & Reviews
from .ratings import Rating

# Fitness & Workouts
from .goals import Exercise, WorkoutSession, SessionExercise
from .fitness_ai import FitnessProfile, AIConversation, AIMessage, FitnessPlan
from .checkins import Checkin
from .leads import GymLead
from .memberships import GymPlan, GymMembership, GymApproval
from .offers import GymCampaign, GymOffer, GymOfferRedemption
from .referrals import (
    ReferralIdentity,
    GymReferralProgram,
    GymReferralAttribution,
    GymReferralCreditReservation,
    GymReferralCreditLedger,
    PaymentRefund,
)
from .events import GymEvent, GymEventRegistration
from .workout_history import WorkoutHistory
from .member_profiles import MemberProfile
from .support import SupportRequest

# Verification system
from .verifications import VerificationApplication, VerificationDocument

# Relationships
from .relationships import UserFavoriteGym, ClientAssignment, GymStaff

# Optional: export all
__all__ = [
    # Authentication
    "User",
    "Session", "OTP", "OAuthAccount", "PasswordResetToken", "AdminInvite",
    
    # Gym
    "Gym", "GymPhoto", "GymDocument",
    
    # Dietician
    "Dietician", "DieticianDocument",
    
    # Financial
    "SubscriptionTier", "Subscription", "Payment", "Invoice", "PaymentReconciliationEvent", "Payout",
    "GymPayoutRequest",

    # Audit logs
    "AuditLog",
    
    # Files
    "File",
    
    # Communication
    "Notification", "NotificationRecipient", "DeviceToken", "NotificationOutbox",
    "NotificationPreference",
    "Announcement", "AnnouncementRead",
    "Message",
    
    # Ratings
    "Rating",
    
    # Fitness
    "Exercise", "WorkoutSession", "SessionExercise",
    "FitnessProfile", "AIConversation", "AIMessage", "FitnessPlan",
    "Checkin",
    "GymLead",
    "GymPlan", "GymMembership", "GymApproval",
    "GymCampaign", "GymOffer", "GymOfferRedemption",
    "ReferralIdentity", "GymReferralProgram", "GymReferralAttribution",
    "GymReferralCreditReservation", "GymReferralCreditLedger", "PaymentRefund",
    "GymEvent", "GymEventRegistration",
    "WorkoutHistory",
    "MemberProfile",
    "SupportRequest",
    
    # Verification
    "VerificationApplication", "VerificationDocument",
    
    # Relationships
    "UserFavoriteGym", "ClientAssignment", "GymStaff",
]
