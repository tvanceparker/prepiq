from datetime import datetime
from typing import Dict, List, Optional
from app.schemas.integrations.pos_dto import POSSyncSummaryOut


def build_sync_message(
    *,
    total_orders_fetched: int,
    total_orders_ingested: int,
    total_orders_failed: int,
    duplicate_orders: int,
    unmapped_items: List[str],
    deduction_failures: List[str],
    status: str,
) -> str:
    if status == "failed" and total_orders_ingested == 0:
        return "Sync failed before any orders were safely ingested."

    message_parts = [
        f"Fetched {total_orders_fetched} order{'s' if total_orders_fetched != 1 else ''}.",
        f"Ingested {total_orders_ingested} order{'s' if total_orders_ingested != 1 else ''}.",
    ]

    if duplicate_orders:
        message_parts.append(
            f"Ignored {duplicate_orders} duplicate order{'s' if duplicate_orders != 1 else ''}."
        )
    if total_orders_failed:
        message_parts.append(
            f"{total_orders_failed} order{'s' if total_orders_failed != 1 else ''} failed."
        )
    if unmapped_items:
        message_parts.append(
            f"{len(unmapped_items)} unmapped item{'s' if len(unmapped_items) != 1 else ''} need review."
        )
    if deduction_failures:
        message_parts.append(
            f"{len(deduction_failures)} order{'s' if len(deduction_failures) != 1 else ''} had deduction failures."
        )

    return " ".join(message_parts)


def build_sync_summary(
    *,
    provider: str,
    sync_id: str,
    start_date: datetime,
    end_date: datetime,
    total_orders_fetched: int,
    total_orders_ingested: int,
    total_items_synced: int,
    duplicate_orders: int,
    failed_orders: List[Dict[str, Optional[str]]],
    unmapped_items: List[str],
    deduction_failures: List[str],
    status_override: Optional[str] = None,
) -> POSSyncSummaryOut:
    total_orders_failed = len(failed_orders)

    if status_override:
        status = status_override
    elif total_orders_failed == 0 and not unmapped_items and not deduction_failures:
        status = "success"
    elif total_orders_ingested == 0 and total_orders_failed > 0:
        status = "failed"
    else:
        status = "partial"

    return POSSyncSummaryOut(
        sync_id=sync_id,
        provider=provider,
        status=status,
        message=build_sync_message(
            total_orders_fetched=total_orders_fetched,
            total_orders_ingested=total_orders_ingested,
            total_orders_failed=total_orders_failed,
            duplicate_orders=duplicate_orders,
            unmapped_items=unmapped_items,
            deduction_failures=deduction_failures,
            status=status,
        ),
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        total_orders_fetched=total_orders_fetched,
        total_orders_ingested=total_orders_ingested,
        total_orders_failed=total_orders_failed,
        total_items_synced=total_items_synced,
        duplicate_orders=duplicate_orders,
        failed_orders=failed_orders,
        unmapped_items=unmapped_items,
        deduction_failures=deduction_failures,
    )
