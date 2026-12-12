def subtotal(items):
    return sum(product.price * quantity for product, quantity in items)


def apply_coupon(amount, coupon):
    if coupon.kind == "fixed":
        return amount - coupon.value
    return round(amount * (1 - coupon.value / 100), 2)


def shipping(amount):
    return 0 if amount >= 99 else 8
