"""Delete stored photos when a record is deleted, including cascades from user deletion."""
import logging

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import SheetRecord

logger = logging.getLogger("records")


@receiver(post_delete, sender=SheetRecord)
def delete_record_files(sender, instance: SheetRecord, **kwargs) -> None:
    storage = instance.image.storage
    names = [f.name for f in (instance.image, instance.thumbnail) if f and f.name]

    def _delete() -> None:
        for name in names:
            try:
                storage.delete(name)
            except OSError:
                logger.warning("Could not delete a stored photo file for a deleted record.")

    transaction.on_commit(_delete)
