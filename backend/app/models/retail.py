"""
SabahBrifingiAI Retail Edition — Çok Şubeli Şarküteri Veri Modelleri
PostgreSQL ve SQLite uyumlu SQLAlchemy 2.0 ORM şeması.
Tüm parasal ve miktar alanları PreciseDecimal ile yönetilir; Float kullanılmaz.
"""

import uuid
from datetime import datetime, date, time
from decimal import Decimal
from typing import Optional, List
from sqlalchemy import (
    Column, String, Integer, Date, Time, DateTime, Boolean,
    ForeignKey, Text, JSON, UniqueConstraint, Index
)
from sqlalchemy.orm import relationship

from backend.app.models.base import Base
from backend.app.core.types import PreciseDecimal


def generate_uuid() -> str:
    return str(uuid.uuid4())


class RetailTenant(Base):
    __tablename__ = "retail_tenants"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    code = Column(String(50), nullable=False, unique=True, index=True)
    name = Column(String(150), nullable=False)
    tax_number = Column(String(50), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    branches = relationship("Branch", back_populates="tenant", cascade="all, delete-orphan")
    users = relationship("RetailUser", back_populates="tenant", cascade="all, delete-orphan")
    categories = relationship("ProductCategory", back_populates="tenant", cascade="all, delete-orphan")
    products = relationship("Product", back_populates="tenant", cascade="all, delete-orphan")


class Branch(Base):
    __tablename__ = "branches"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    code = Column(String(50), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    sort_order = Column(Integer, default=1, nullable=False)
    city = Column(String(100), default="İstanbul", nullable=False)
    address = Column(String(300), nullable=True)
    manager_name = Column(String(150), nullable=True)
    manager_phone = Column(String(50), nullable=True)
    square_meters = Column(PreciseDecimal(precision=8, scale=2), default=Decimal("120.00"), nullable=False)
    opening_time = Column(Time, default=time(8, 0), nullable=False)
    closing_time = Column(Time, default=time(22, 0), nullable=False)
    target_daily_turnover = Column(PreciseDecimal(precision=14, scale=2), default=Decimal("40000.00"), nullable=False)
    last_sync_at = Column(DateTime, nullable=True)
    sync_status = Column(String(30), default="HEALTHY", nullable=False) # HEALTHY, DELAYED, OFFLINE
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    tenant = relationship("RetailTenant", back_populates="branches")
    users = relationship("RetailUser", back_populates="branch")
    batches = relationship("ProductBatch", back_populates="branch")
    movements = relationship("InventoryMovement", back_populates="branch")
    sales = relationship("SalesTransaction", back_populates="branch")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_tenant_branch_code"),
    )


class RetailUser(Base):
    __tablename__ = "retail_users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    branch_id = Column(String(36), ForeignKey("branches.id"), nullable=True, index=True) # HQ kullanıcılarında boştur
    username = Column(String(100), nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(150), nullable=True)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False) # OWNER, BRANCH_MGR, CASHIER, WAREHOUSE
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    tenant = relationship("RetailTenant", back_populates="users")
    branch = relationship("Branch", back_populates="users")

    __table_args__ = (
        UniqueConstraint("tenant_id", "username", name="uq_tenant_username"),
    )


class VatRate(Base):
    __tablename__ = "vat_rates"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(100), nullable=False) # Örn: 'Temel Gıda (%1)', 'Şarküteri (%10)'
    rate = Column(PreciseDecimal(precision=6, scale=4), nullable=False) # 0.0100, 0.1000, 0.2000
    valid_from = Column(Date, nullable=False, default=date.today)
    valid_to = Column(Date, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)


class ProductCategory(Base):
    __tablename__ = "product_categories"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    code = Column(String(50), nullable=False)
    name = Column(String(150), nullable=False)
    description = Column(String(255), nullable=True)

    tenant = relationship("RetailTenant", back_populates="categories")
    products = relationship("Product", back_populates="category")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_tenant_category_code"),
    )


class Product(Base):
    __tablename__ = "products"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    category_id = Column(String(36), ForeignKey("product_categories.id"), nullable=False, index=True)
    vat_rate_id = Column(String(36), ForeignKey("vat_rates.id"), nullable=False)
    
    barcode = Column(String(64), nullable=False, index=True)
    sku_code = Column(String(64), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    unit = Column(String(20), nullable=False, default="KG") # KG, GR, ADET, PAKET
    is_weighted = Column(Boolean, default=True, nullable=False) # Terazi ürünü mü?
    pack_multiplier = Column(PreciseDecimal(precision=12, scale=3), nullable=True) # Paket ise kg/adet katsayısı
    pack_base_unit = Column(String(20), default="KG", nullable=False)
    
    shelf_life_days = Column(Integer, default=30, nullable=False)
    min_stock_level = Column(PreciseDecimal(precision=12, scale=3), default=Decimal("5.000"), nullable=False)
    max_stock_level = Column(PreciseDecimal(precision=12, scale=3), default=Decimal("50.000"), nullable=False)
    storage_condition = Column(String(100), default="Soğuk Hava (+4°C)", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    tenant = relationship("RetailTenant", back_populates="products")
    category = relationship("ProductCategory", back_populates="products")
    vat_rate = relationship("VatRate")
    batches = relationship("ProductBatch", back_populates="product")

    __table_args__ = (
        UniqueConstraint("tenant_id", "barcode", name="uq_tenant_barcode"),
        UniqueConstraint("tenant_id", "sku_code", name="uq_tenant_sku_code"),
    )


class ProductBatch(Base):
    """FEFO ve Parti Bazlı Stok Takibi."""
    __tablename__ = "product_batches"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    branch_id = Column(String(36), ForeignKey("branches.id"), nullable=False, index=True)
    product_id = Column(String(36), ForeignKey("products.id"), nullable=False, index=True)
    
    batch_code = Column(String(100), nullable=False, index=True)
    expiration_date = Column(Date, nullable=False, index=True) # FEFO sıralaması bu alana göredir
    received_date = Column(Date, nullable=False, default=date.today)
    
    initial_quantity = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    current_quantity = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    unit_cost_ex_vat = Column(PreciseDecimal(precision=14, scale=4), nullable=False) # KDV hariç parti alış maliyeti
    
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    branch = relationship("Branch", back_populates="batches")
    product = relationship("Product", back_populates="batches")
    movements = relationship("InventoryMovement", back_populates="batch")
    allocations = relationship("SalesItemBatchAllocation", back_populates="batch")

    __table_args__ = (
        Index("ix_branch_product_fefo", "branch_id", "product_id", "expiration_date", "current_quantity"),
    )


class InventoryMovement(Base):
    """
    Merkezi Değiştirilemez Stok Hareket Defteri (Immutability).
    Her hareket miktar ve maliyet yönüyle çift taraflı kayıt altına alınır.
    """
    __tablename__ = "inventory_movements"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    branch_id = Column(String(36), ForeignKey("branches.id"), nullable=False, index=True)
    product_id = Column(String(36), ForeignKey("products.id"), nullable=False, index=True)
    batch_id = Column(String(36), ForeignKey("product_batches.id"), nullable=True, index=True)
    
    movement_type = Column(String(40), nullable=False, index=True)
    # GOODS_RECEIPT, SALE, CUSTOMER_RETURN, SPOILAGE, PREP_CONSUMPTION,
    # PREP_OUTPUT, TRANSFER_OUT, TRANSFER_IN, STOCK_COUNT_ADJUSTMENT, MANUAL_ADJUSTMENT
    
    quantity_in = Column(PreciseDecimal(precision=12, scale=3), default=Decimal("0.000"), nullable=False)
    quantity_out = Column(PreciseDecimal(precision=12, scale=3), default=Decimal("0.000"), nullable=False)
    base_unit = Column(String(20), default="KG", nullable=False)
    
    unit_cost = Column(PreciseDecimal(precision=14, scale=4), default=Decimal("0.0000"), nullable=False)
    total_cost = Column(PreciseDecimal(precision=14, scale=2), default=Decimal("0.00"), nullable=False)
    
    source_type = Column(String(50), nullable=False) # SALES_TRANSACTION, SPOILAGE_RECORD, CUTTING_LOG, TRANSFER, COUNT
    source_id = Column(String(36), nullable=False, index=True)
    event_uuid = Column(String(36), nullable=True, index=True)
    
    created_by = Column(String(36), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    branch = relationship("Branch", back_populates="movements")
    product = relationship("Product")
    batch = relationship("ProductBatch", back_populates="movements")


class SalesTransaction(Base):
    """Kasa ve Satış Fişi Üst Bilgisi."""
    __tablename__ = "sales_transactions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    branch_id = Column(String(36), ForeignKey("branches.id"), nullable=False, index=True)
    receipt_no = Column(String(100), nullable=False, index=True)
    transaction_uuid = Column(String(36), nullable=False, unique=True, index=True) # Idempotent Anahtarı
    
    cashier_id = Column(String(36), nullable=True)
    transaction_time = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    payment_method = Column(String(30), default="CREDIT_CARD", nullable=False) # CASH, CREDIT_CARD, MEAL_CARD, SPLIT
    
    gross_amount = Column(PreciseDecimal(precision=14, scale=2), nullable=False) # KDV Dahil Brüt Tutar
    discount_amount = Column(PreciseDecimal(precision=14, scale=2), default=Decimal("0.00"), nullable=False)
    net_amount_ex_vat = Column(PreciseDecimal(precision=14, scale=2), nullable=False) # KDV Hariç Net Satış
    vat_amount = Column(PreciseDecimal(precision=14, scale=2), nullable=False)
    total_cost_amount = Column(PreciseDecimal(precision=14, scale=2), default=Decimal("0.00"), nullable=False) # SMM
    
    status = Column(String(40), default="COMPLETED", nullable=False) # PENDING_BATCH_ALLOCATION, SETTLED, COMPLETED, CANCELLED, RECONCILIATION_REQ
    data_source = Column(String(30), default="EXCEL_IMPORT", nullable=False) # EXCEL_IMPORT, MANUAL_ENTRY, POS_IMPORT
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    branch = relationship("Branch", back_populates="sales")
    items = relationship("SalesItem", back_populates="transaction", cascade="all, delete-orphan")


class SalesItem(Base):
    """Satış Fişi Kalemleri."""
    __tablename__ = "sales_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    transaction_id = Column(String(36), ForeignKey("sales_transactions.id"), nullable=False, index=True)
    product_id = Column(String(36), ForeignKey("products.id"), nullable=False, index=True)
    
    quantity = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    unit = Column(String(20), default="KG", nullable=False)
    unit_price_inc_vat = Column(PreciseDecimal(precision=14, scale=4), nullable=False)
    discount_amount = Column(PreciseDecimal(precision=14, scale=2), default=Decimal("0.00"), nullable=False)
    net_amount_ex_vat = Column(PreciseDecimal(precision=14, scale=2), nullable=False)
    vat_rate = Column(PreciseDecimal(precision=6, scale=4), nullable=False)
    total_cost_amount = Column(PreciseDecimal(precision=14, scale=2), default=Decimal("0.00"), nullable=False) # FEFO partilerinden gelen maliyet toplamı

    transaction = relationship("SalesTransaction", back_populates="items")
    product = relationship("Product")
    batch_allocations = relationship("SalesItemBatchAllocation", back_populates="sales_item", cascade="all, delete-orphan")


class SalesItemBatchAllocation(Base):
    """Bir satış kaleminin birden fazla partiden FEFO ile karşılanmasını sağlayan ara tablo."""
    __tablename__ = "sales_item_batch_allocations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    sales_item_id = Column(String(36), ForeignKey("sales_items.id"), nullable=False, index=True)
    batch_id = Column(String(36), ForeignKey("product_batches.id"), nullable=False, index=True)
    
    allocated_quantity = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    unit_cost = Column(PreciseDecimal(precision=14, scale=4), nullable=False)
    total_cost = Column(PreciseDecimal(precision=14, scale=2), nullable=False)
    allocation_method = Column(String(30), default="FEFO_AUTO", nullable=False) # FEFO_AUTO, MANUAL_OVERRIDE
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    sales_item = relationship("SalesItem", back_populates="batch_allocations")
    batch = relationship("ProductBatch", back_populates="allocations")


class SpoilageRecord(Base):
    """Doğrudan Fire ve Zayiat Kaydı (Tezgâh firesi, SKT aşımı, bozulma)."""
    __tablename__ = "spoilage_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    branch_id = Column(String(36), ForeignKey("branches.id"), nullable=False, index=True)
    product_id = Column(String(36), ForeignKey("products.id"), nullable=False, index=True)
    batch_id = Column(String(36), ForeignKey("product_batches.id"), nullable=True, index=True)
    recorded_by_user_id = Column(String(36), nullable=True)
    
    quantity = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    unit_cost = Column(PreciseDecimal(precision=14, scale=4), nullable=False)
    total_loss_amount = Column(PreciseDecimal(precision=14, scale=2), nullable=False)
    
    reason = Column(String(50), nullable=False) # SKT_EXPIRED, SPOILAGE, COLD_CHAIN_VIOLATION, PACKAGING_DAMAGE, COUNT_DEFICIT, OTHER
    is_prep_loss = Column(Boolean, default=False, nullable=False) # Kesim firesi True ise operasyonel kârdan düşülmez
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    product = relationship("Product")
    batch = relationship("ProductBatch")


class CuttingAndPrepLog(Base):
    """Kesim ve Hazırlık Dönüşüm Kaydı (Tekil Atomik Reçete)."""
    __tablename__ = "cutting_and_prep_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    branch_id = Column(String(36), ForeignKey("branches.id"), nullable=False, index=True)
    
    parent_product_id = Column(String(36), ForeignKey("products.id"), nullable=False)
    parent_batch_id = Column(String(36), ForeignKey("product_batches.id"), nullable=False)
    parent_consumed_qty = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    parent_unit_cost = Column(PreciseDecimal(precision=14, scale=4), nullable=False)
    
    child_product_id = Column(String(36), ForeignKey("products.id"), nullable=False)
    child_batch_id = Column(String(36), ForeignKey("product_batches.id"), nullable=False)
    net_produced_qty = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    prep_loss_qty = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    new_effective_unit_cost = Column(PreciseDecimal(precision=14, scale=4), nullable=False)
    
    operation_time = Column(DateTime, default=datetime.utcnow, nullable=False)
    operator_user_id = Column(String(36), nullable=True)


class StockTransfer(Base):
    """Şubeler Arası Çift Taraflı Doğrulamalı Transfer."""
    __tablename__ = "stock_transfers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    transfer_code = Column(String(50), nullable=False, unique=True, index=True)
    source_branch_id = Column(String(36), ForeignKey("branches.id"), nullable=False, index=True)
    target_branch_id = Column(String(36), ForeignKey("branches.id"), nullable=False, index=True)
    
    status = Column(String(30), default="DRAFT", nullable=False) # DRAFT, DISPATCHED, RECEIVED, DISCREPANCY, RECONCILED
    dispatched_at = Column(DateTime, nullable=True)
    received_at = Column(DateTime, nullable=True)
    created_by = Column(String(36), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    items = relationship("StockTransferItem", back_populates="transfer", cascade="all, delete-orphan")


class StockTransferItem(Base):
    __tablename__ = "stock_transfer_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    transfer_id = Column(String(36), ForeignKey("stock_transfers.id"), nullable=False, index=True)
    product_id = Column(String(36), ForeignKey("products.id"), nullable=False)
    batch_id = Column(String(36), ForeignKey("product_batches.id"), nullable=False)
    
    dispatched_qty = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    received_qty = Column(PreciseDecimal(precision=12, scale=3), default=Decimal("0.000"), nullable=False)
    difference_qty = Column(PreciseDecimal(precision=12, scale=3), default=Decimal("0.000"), nullable=False)
    discrepancy_reason = Column(String(255), nullable=True)

    transfer = relationship("StockTransfer", back_populates="items")


class StockCount(Base):
    """Fiziksel Stok Sayımı."""
    __tablename__ = "stock_counts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("retail_tenants.id"), nullable=False, index=True)
    branch_id = Column(String(36), ForeignKey("branches.id"), nullable=False, index=True)
    count_date = Column(Date, default=date.today, nullable=False)
    status = Column(String(30), default="DRAFT", nullable=False) # DRAFT, APPLIED, CANCELLED
    created_by = Column(String(36), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    items = relationship("StockCountItem", back_populates="stock_count", cascade="all, delete-orphan")


class StockCountItem(Base):
    __tablename__ = "stock_count_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    count_id = Column(String(36), ForeignKey("stock_counts.id"), nullable=False, index=True)
    product_id = Column(String(36), ForeignKey("products.id"), nullable=False)
    batch_id = Column(String(36), ForeignKey("product_batches.id"), nullable=True)
    
    system_qty = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    counted_qty = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    difference_qty = Column(PreciseDecimal(precision=12, scale=3), nullable=False)
    financial_impact = Column(PreciseDecimal(precision=14, scale=2), default=Decimal("0.00"), nullable=False)

    stock_count = relationship("StockCount", back_populates="items")


class OutboxEvent(Base):
    """Şube SQLite Olay Kuyruğu."""
    __tablename__ = "outbox_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    branch_id = Column(String(36), nullable=False, index=True)
    event_uuid = Column(String(36), nullable=False, unique=True, index=True)
    sequence_no = Column(Integer, nullable=False, index=True)
    event_type = Column(String(50), nullable=False) # SALES_CREATED, SPOILAGE_LOGGED, PREP_LOGGED, TRANSFER_DISPATCHED
    payload = Column(JSON, nullable=False)
    status = Column(String(30), default="PENDING", nullable=False) # PENDING, SYNCED, QUARANTINED, FAILED
    retry_count = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class ProcessedEvent(Base):
    """Merkezi PostgreSQL İdempotent Olay Koruması."""
    __tablename__ = "processed_events"

    event_uuid = Column(String(36), primary_key=True)
    branch_id = Column(String(36), nullable=False, index=True)
    sequence_no = Column(Integer, nullable=False)
    event_type = Column(String(50), nullable=False)
    processed_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class AuditLog(Base):
    """Denetim İzi Kaydı."""
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), nullable=False, index=True)
    branch_id = Column(String(36), nullable=True, index=True)
    user_id = Column(String(36), nullable=True, index=True)
    action = Column(String(50), nullable=False) # INSERT, UPDATE, CANCEL, MANUAL_OVERRIDE
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(36), nullable=False, index=True)
    old_values = Column(JSON, nullable=True)
    new_values = Column(JSON, nullable=True)
    reason = Column(Text, nullable=False)
    ip_address = Column(String(50), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

