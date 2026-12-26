import requests

BASE_URL = "https://apiportal.eps.rs/api"

def get_meters(email, password):
    with requests.Session() as session:
        login_res = session.post(f"{BASE_URL}/account/authenticate",
                                 json={"username": email, "password": password, "deviceTypeId": 1})
        if login_res.status_code != 200:
            return None

        token = (login_res.json().get("token") or {}).get("accessToken")
        if not token:
            return None
        session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json"
        })

        contracts = _search(session, "contracts/commercial-contracts/search",
                            {"sortColumnName": "id", "sortColumnDirection": "DESC"})
        contracts_res = session.get(f"{BASE_URL}/contracts/commercial-contracts")
        contract_details = {
            str(contract["id"]): contract
            for contract in contracts_res.json()
        } if contracts_res.status_code == 200 else {}
        meters = {}
        for contract in contracts:
            c_id = contract["id"]
            details = contract_details.get(str(c_id), {})
            contract_number = details.get("commercialContractsNumber") or contract.get("commercialContractsNumber")
            customer_name = details.get("customerName") or contract.get("customerName")
            address = details.get("address") or contract.get("address")
            points = _search(session, "metering/points-of-deliveries/search",
                             {"commercialContractId": c_id})
            for point in points:
                d_id = point["id"]
                point_number = point.get("pointOfDeliveryNumber") or d_id
                point_name = point.get("text")
                if not point_name and point.get("pointOfDeliveryName"):
                    point_name = f"{point_number} - {point['pointOfDeliveryName']}"
                meter_contract_number = contract_number or point.get("commercialContractsNumber")
                meter_customer_name = customer_name or point.get("customerName")
                meter_address = address or point.get("address") or point.get("pointOfDeliveryAddress")
                meter_name = details.get("text") or contract.get("text")
                if meter_customer_name and meter_address and meter_contract_number:
                    meter_name = f"{meter_customer_name} - {meter_address} ({meter_contract_number})"
                if meter_name and len(points) > 1:
                    meter_name = f"{meter_name} / {point_name or point_number}"
                meter_name = meter_name or point_name
                meters[f"{c_id}_{d_id}"] = {
                    "contract_id": c_id,
                    "delivery_id": d_id,
                    "commercialContractsNumber": meter_contract_number,
                    "customerName": meter_customer_name,
                    "address": meter_address,
                    "meter_name": meter_name or f"{contract_number or c_id} / {point_number} (ID {d_id})"
                }
        return meters


def _search(session, path, filters):
    response = session.post(f"{BASE_URL}/{path}", json={**filters, "take": 0})
    response.raise_for_status()
    return response.json()["data"]


def get_eps_full_data(email, password, contract_id, delivery_id):
    with requests.Session() as session:
        # 1. Autentifikacija
        login_res = session.post(f"{BASE_URL}/account/authenticate", 
                                 json={"username": email, "password": password, "deviceTypeId": 1})
        if login_res.status_code != 200: 
            return None
        
        token = (login_res.json().get("token") or {}).get("accessToken")
        if not token:
            return None
        session.headers.update({
            "Authorization": f"Bearer {token}", 
            "Accept": "application/json", 
            "Content-Type": "application/json"
        })

        # 2. Ugovori (Saldo i broj ugovora)
        contracts_res = session.get(f"{BASE_URL}/contracts/commercial-contracts")
        contracts_data = contracts_res.json() if contracts_res.status_code == 200 else []
        
        # 3. Upozorenja (Opomene)
        warnings_res = session.get(f"{BASE_URL}/finances/warnings")
        warnings = warnings_res.json() if warnings_res.status_code == 200 else []
        
        # 4. Poruke (Obaveštenja sistema)
        messages_res = session.post(f"{BASE_URL}/administration/messages/search", 
                                    json={"take": 5, "sortColumnName": "sentAt", "sortColumnDirection": "DESC"})
        messages = messages_res.json().get("data", []) if messages_res.status_code == 200 else []

        # 5. Priprema parametara za finansije i potrošnju
        c_id = contract_id
        d_id = delivery_id
        params = {"commercialContractId": c_id, "PointOfDeliveryId": d_id}
        contract = next((c for c in contracts_data if str(c.get("id")) == str(c_id)), {})

        # 6. Poslednji račun
        doc_res = session.post(f"{BASE_URL}/finances/financial-documents/search", 
                               json={"take": 1, "commercialContractId": c_id})
        doc_list = doc_res.json().get("data", [])
        doc_details = {}
        if doc_list:
            doc_id = doc_list[0]["id"]
            doc_details = session.get(f"{BASE_URL}/finances/financial-documents/{doc_id}").json()

        # 7. Potrošnja
        kwh_res = session.get(f"{BASE_URL}/dashboard/consumption-last-twelve-months", params=params)
        rsd_res = session.get(f"{BASE_URL}/dashboard/consumption-amount-last-twelve-months", params=params)

        # Povratni objekat za Home Assistant senzor
        return {
            "status": "OK",
            "finansije": {
                "iznos": doc_details.get("amount", 0.0), 
                "poziv_na_broj": doc_details.get("paymentReference", ""), 
                "rok_dospeca": doc_details.get("dueDate", "")[:10] if doc_details.get("dueDate") else ""
            },
            "status_duga": {
                "balance_amount": contract.get("balanceAmount", 0.0),
                "commercial_contracts_number": contract.get("commercialContractsNumber", "")
            },
            "opomene": warnings,
            "poruke": messages,
            "potrosnja_kwh": kwh_res.json() if kwh_res.status_code == 200 else [],
            "potrosnja_rsd": rsd_res.json() if rsd_res.status_code == 200 else []
        }
