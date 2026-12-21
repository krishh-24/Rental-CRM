from django.db import migrations


def backfill_rent_payments(apps, schema_editor):
    RentPayment = apps.get_model('rentals', 'RentPayment')
    FinancialTransaction = apps.get_model('finance', 'FinancialTransaction')

    for payment in RentPayment.objects.select_related(
        'rent_charge__lease__shop',
        'rent_charge__lease__tenant',
    ).all():
        if FinancialTransaction.objects.filter(rent_payment_id=payment.pk).exists():
            continue

        charge = payment.rent_charge
        lease = charge.lease
        shop = lease.shop
        month_label = charge.billing_month.strftime('%B %Y') if charge.billing_month else ''
        desc_parts = [
            f"Rent payment for {shop.name_or_number} ({month_label}) - {lease.tenant.full_name}"
        ]
        if payment.notes:
            desc_parts.append(payment.notes)

        FinancialTransaction.objects.create(
            transaction_type='income',
            category='rental_income',
            amount=payment.amount,
            transaction_date=payment.payment_date,
            shop_id=shop.pk,
            lease_id=lease.pk,
            rent_payment_id=payment.pk,
            payment_method=payment.payment_method,
            reference_number=payment.reference_number,
            description=' | '.join(desc_parts),
            created_by_id=payment.recorded_by_id,
            is_void=payment.is_void,
            void_reason=payment.void_reason,
            voided_at=payment.voided_at,
            voided_by_id=payment.voided_by_id,
        )


def reverse_noop(apps, schema_editor):
    # Posted financial records are intentionally not deleted on reverse
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('finance', '0001_initial'),
        ('rentals', '0002_rentcharge_rentpayment_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill_rent_payments, reverse_noop),
    ]
