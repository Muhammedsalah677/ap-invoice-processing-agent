
from app.data_loader import load_company_data


def main():
    data = load_company_data()

    print("Company data loaded successfully.")
    print(f"Vendors: {len(data['vendors'])}")
    print(f"Purchase orders: {len(data['purchase_orders'])}")
    print(f"Goods receipts: {len(data['goods_receipts'])}")
    print(f"Invoices: {len(data['invoices'])}")
    print("Approval policies loaded.")


if __name__ == "__main__":
    main()
