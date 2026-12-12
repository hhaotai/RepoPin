from pricing import apply_coupon, shipping, subtotal


def checkout(items, coupon, gateway):
    total = subtotal(items)
    delivery = shipping(total)
    if coupon:
        total = apply_coupon(total, coupon)
    return gateway.charge(total + delivery)
