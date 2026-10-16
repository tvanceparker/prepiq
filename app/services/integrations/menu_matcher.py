"""Fuzzy menu matching proposals; mapping persistence has a separate owner."""

from difflib import SequenceMatcher
from typing import List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models.menu_items_orm import MenuItem
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.integrations.pos_item_mappings_repo import POSItemMappingsRepository
import logging

logger = logging.getLogger(__name__)


class POSMenuMatcher:
    """
    Service for automatically matching external POS items to internal menu items
    using fuzzy string matching algorithms.
    """

    # Confidence threshold for automatic mapping
    HIGH_CONFIDENCE_THRESHOLD = 0.80  # 80% similarity
    MEDIUM_CONFIDENCE_THRESHOLD = 0.60  # 60% similarity

    def __init__(
        self,
        db: AsyncSession,
        restaurant_id: int,
        menu_item_repo: MenuItemRepository,
        pos_item_mappings_repo: POSItemMappingsRepository,
    ):
        self.db = db
        self.restaurant_id = restaurant_id
        self.menu_item_repo = menu_item_repo
        self.pos_item_mappings_repo = pos_item_mappings_repo

    @staticmethod
    def calculate_similarity(str1: str, str2: str) -> float:
        """
        Calculate similarity ratio between two strings using SequenceMatcher.
        Returns a value between 0.0 and 1.0 (0% to 100% similarity).
        """
        # Normalize strings for better matching
        s1 = (str1 or "").lower().strip()
        s2 = (str2 or "").lower().strip()

        # Use SequenceMatcher for fuzzy comparison
        similarity = SequenceMatcher(None, s1, s2).ratio()

        return round(similarity, 2)

    async def find_best_match(
        self, external_item_name: str, menu_items: Optional[List[MenuItem]] = None
    ) -> Optional[Tuple[MenuItem, float]]:
        """
        Find the best matching menu item for an external item name.
        Returns tuple of (MenuItem, confidence_score) or None if no good match found.
        """
        # Get all active menu items if not provided
        if menu_items is None:
            menu_items = await self.menu_item_repo.get_active_menu_items(
                for_update=True
            )

        if not menu_items:
            logger.warning(f"No menu items found for restaurant {self.restaurant_id}")
            return None

        best_match = None
        highest_score = 0.0

        for menu_item in menu_items:
            if not menu_item.is_active or menu_item.restaurant_id != self.restaurant_id:
                continue
            similarity = self.calculate_similarity(external_item_name, menu_item.name)

            if similarity > highest_score:
                highest_score = similarity
                best_match = menu_item

        # Only return matches above minimum threshold
        if highest_score >= self.MEDIUM_CONFIDENCE_THRESHOLD:
            return (best_match, highest_score)

        return None
