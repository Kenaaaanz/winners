from decimal import Decimal

from django.test import TestCase

from core.models import Category, Product


class ProductStockStatusTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Test category')

    def create_product(self, sku, quantity, threshold=10):
        return Product.objects.create(
            sku=sku,
            barcode=sku,
            name=sku,
            category=self.category,
            product_type='OTHER',
            cost_price=Decimal('5.00'),
            selling_price=Decimal('10.00'),
            quantity=quantity,
            low_stock_threshold=threshold,
        )

    def test_zero_stock_is_out_of_stock_not_low_stock(self):
        out = self.create_product('OUT-1', 0)
        low = self.create_product('LOW-1', 5)
        healthy = self.create_product('OK-1', 11)

        self.assertFalse(out.is_low_stock)
        self.assertTrue(low.is_low_stock)
        self.assertFalse(healthy.is_low_stock)
