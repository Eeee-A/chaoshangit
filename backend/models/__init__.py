from .user import User, SmsCode, LoginAttempt
from .food import FoodCategory, Food
from .heritage import Heritage, FolkEvent
from .chat import ChatMessage
from .trip import TripPlan
from .community import CommunityPost, PostComment, PostLike
from .message import PrivateMessage
from .dashboard import WeatherRecord
from .favorite import UserFavorite
from .click_log import UserClickLog
from .session import ChatSession
from .system_config import SystemConfig
from .hotel import Hotel
from .xinqi import XinqiSpot

__all__ = [
    "User", "SmsCode", "LoginAttempt",
    "FoodCategory", "Food",
    "Heritage", "FolkEvent",
    "ChatMessage",
    "TripPlan",
    "CommunityPost", "PostComment", "PostLike",
    "PrivateMessage",
    "WeatherRecord",
    "UserFavorite",
    "UserClickLog",
    "ChatSession",
    "SystemConfig",
    "Hotel",
    "XinqiSpot",
]
