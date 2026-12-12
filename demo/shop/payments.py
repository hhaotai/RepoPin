class Gateway:
    def charge(self, amount):
        if amount < 0:
            raise ValueError("negative payable amount")
        return {"amount": amount, "state": "paid"}
