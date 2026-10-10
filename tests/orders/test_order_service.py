import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.order_service import OrderService
from app.schemas.order_dto import OrderCreate, OrderItemCreate, ModifierCreate
from app.repositories.orders_repo import OrdersRepository
from app.repositories.order_items_repo import OrderItemsRepository
from app.repositories.order_item_modifiers_repo import OrderItemModifiersRepository
from app.repositories.payments_repo import PaymentsRepository
from app.repositories.menu_items_repo import MenuItemRepository
from app.repositories.sales_repo import SalesRepository
from app.repositories.restaurants_repo import RestaurantRepository
from app.sockets.connection_manager import manager


class TestOrderService:
    @pytest.fixture
    def mock_db(self):
        return AsyncMock()

    @pytest.fixture
    def mock_repos(self, mock_db):
        """Create mock repositories"""
        orders_repo = AsyncMock(spec=OrdersRepository)
        order_items_repo = AsyncMock(spec=OrderItemsRepository)
        modifiers_repo = AsyncMock(spec=OrderItemModifiersRepository)
        payments_repo = AsyncMock(spec=PaymentsRepository)
        menu_repo = AsyncMock(spec=MenuItemRepository)
        sales_repo = AsyncMock(spec=SalesRepository)
        restaurant_repo = AsyncMock(spec=RestaurantRepository)

        return {
            'orders': orders_repo,
            'order_items': order_items_repo,
            'modifiers': modifiers_repo,
            'payments': payments_repo,
            'menu': menu_repo,
            'sales': sales_repo,
            'restaurant': restaurant_repo
        }

    @pytest.fixture
    def order_service(self, mock_db, mock_repos):
        """Create OrderService with mocked dependencies"""
        service = OrderService(mock_db, 1, 'pro', 1)
        # Override the repositories with mocks
        service.order_repo = mock_repos['orders']
        service.order_item_repo = mock_repos['order_items']
        service.mod_repo = mock_repos['modifiers']
        service.payment_repo = mock_repos['payments']
        service.menu_repo = mock_repos['menu']
        service.restaurant_repo = mock_repos['restaurant']
        service.inventory_helper.is_real_time_enabled = AsyncMock(return_value=False)
        return service

    @pytest.mark.asyncio
    async def test_update_order_status(self, order_service, mock_repos):
        """Test order status update"""
        await order_service.update_order_status(123, 'completed')

        mock_repos['orders'].update.assert_called_once_with(123, {'order_status': 'completed'})

    @pytest.mark.asyncio
    async def test_get_active_orders(self, order_service, mock_repos):
        """Test retrieving active orders"""
        order1 = MagicMock(order_id=1, external_id="A", sales_channel="in-house", order_status="open", subtotal=1, tax=1, discount=1, total=1)
        order2 = MagicMock(order_id=2, external_id="B", sales_channel="in-house", order_status="ready", subtotal=2, tax=0, discount=0, total=2)
        mock_repos['orders'].get_active_orders.return_value = [order1, order2]
        mock_repos['order_items'].get_by_order_id.return_value = []

        result = await order_service.get_active_orders()

        assert len(result) == 2
        assert result[0]["order_id"] == 1
        mock_repos['orders'].get_active_orders.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_menu_items_basic_tier(self, order_service, mock_repos):
        """Test menu items retrieval for basic tier"""
        # Create proper mock items with attributes
        mock_item1 = MagicMock()
        mock_item1.menu_item_id = 1
        mock_item1.name = 'Burger'
        mock_item1.price = 10.99
        mock_item1.category = 'Main'
        mock_item1.is_active = True

        mock_item2 = MagicMock()
        mock_item2.menu_item_id = 2
        mock_item2.name = 'Fries'
        mock_item2.price = 4.99
        mock_item2.category = 'Side'
        mock_item2.is_active = True

        mock_repos['menu'].get_all.return_value = [mock_item1, mock_item2]

        order_service.subscription_tier = 'basic'
        result = await order_service.get_menu_items()

        assert len(result) == 2
        assert result[0]['menu_item_id'] == 1
        assert result[0]['tier'] == 'basic'
        assert 'recipe_snapshot' not in result[0]  # Basic tier shouldn't have recipes

    @pytest.mark.asyncio
    async def test_get_menu_items_pro_tier(self, order_service, mock_repos):
        """Test menu items retrieval for legacy pro tier normalized to full."""
        # Create a proper mock item with attributes
        mock_item = MagicMock()
        mock_item.menu_item_id = 1
        mock_item.name = 'Burger'
        mock_item.price = 10.99
        mock_item.category = 'Main'
        mock_item.is_active = True

        mock_repos['menu'].get_all.return_value = [mock_item]

        order_service.subscription_tier = 'pro'
        result = await order_service.get_menu_items()

        assert len(result) == 1
        assert result[0]['tier'] == 'full'
        assert result[0]['menu_item_id'] == 1
        assert result[0]['name'] == 'Burger'
        assert result[0]['price'] == 10.99
        # Legacy pro normalizes to full, but the payload remains the lightweight menu shape.

    @pytest.mark.asyncio
    async def test_get_sales_channels(self, order_service, mock_repos):
        """Test sales channels retrieval"""
        expected_channels = ['in-house', 'take-out', 'delivery']
        mock_repos['restaurant'].get_sales_channels.return_value = expected_channels

        result = await order_service.get_sales_channels()

        assert result == expected_channels
        mock_repos['restaurant'].get_sales_channels.assert_called_once()

    @pytest.mark.asyncio
    async def test_cancel_order(self, order_service, mock_repos):
        """Test order cancellation"""
        await order_service.cancel_order(123)

        mock_repos['orders'].update.assert_called_once_with(123, {'order_status': 'cancelled'})
