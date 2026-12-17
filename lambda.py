import json
import boto3
import time
from decimal import Decimal

# Initialize DynamoDB resource (eu-north-1)
dynamodb = boto3.resource('dynamodb')

# Phase 1 & Phase 2 Tables
guests_table = dynamodb.Table('GrandHorizonGuests')
folios_table = dynamodb.Table('GrandHorizon_Folios')
pos_table = dynamodb.Table('GrandHorizon_POS_Orders')
hk_table = dynamodb.Table('GrandHorizon_Housekeeping')
emp_table = dynamodb.Table('GrandHorizon_Employees')
inv_table = dynamodb.Table('GrandHorizon_Inventory')

CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Amz-Date,X-Api-Key",
    "Access-Control-Allow-Methods": "OPTIONS,GET,POST,PUT,DELETE"
}

def decimal_default(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError

def send_response(status_code, payload):
    return {
        'statusCode': status_code,
        'headers': CORS_HEADERS,
        'body': json.dumps(payload, default=decimal_default)
    }

def parse_body(event):
    """Safely parses JSON body converting all floats to DynamoDB-compatible Decimal."""
    raw = event.get('body') or '{}'
    return json.loads(raw, parse_float=Decimal)

def lambda_handler(event, context):
    http_method = event.get('httpMethod', '')
    path = event.get('path', '') or event.get('rawPath', '') or '/register'

    # 1. Preflight CORS
    if http_method == 'OPTIONS':
        return send_response(200, {'message': 'CORS preflight OK'})

    try:
        # =====================================================================
        # MODULE 1: GUEST CHECK-IN, CHECK-OUT & ROOM CHANGE (/register)
        # =====================================================================
        if '/register' in path:
            if http_method == 'GET':
                items = guests_table.scan().get('Items', [])
                return send_response(200, items)

            elif http_method == 'POST':
                body = parse_body(event)
                if not body.get('email'):
                    return send_response(400, {'error': 'Email is required as partition key'})

                guests_table.put_item(Item=body)

                room_num = str(body.get('roomNumber', '')).strip()
                if room_num:
                    bill_id = f"BILL-{room_num}-{int(time.time())}"
                    deposit = Decimal(str(body.get('depositAmount', '0.00') or '0.00'))
                    tariff = Decimal(str(body.get('roomTariff', '6500.00') or '6500.00'))

                    folios_table.put_item(Item={
                        'folioId': bill_id,
                        'roomNumber': room_num,
                        'guestEmail': body.get('email'),
                        'guestName': body.get('fullName', f"{body.get('firstName', '')} {body.get('lastName', '')}".strip()),
                        'roomTariff': tariff,
                        'deposit': deposit,
                        'charges': [],
                        'status': 'OPEN',
                        'createdAt': int(time.time())
                    })

                    hk_table.put_item(Item={
                        'roomNumber': room_num,
                        'status': 'OCCUPIED',
                        'lastUpdated': int(time.time()),
                        'notes': f"Checked in: {body.get('fullName', body.get('email'))}"
                    })

                return send_response(200, {'message': 'Guest checked in successfully', 'data': body})

            elif http_method == 'PUT':
                body = parse_body(event)
                email = body.get('email')

                if not email:
                    return send_response(400, {'error': 'Email primary key is required for updates'})

                if body.get('status') == 'CHECKED_OUT':
                    guests_table.update_item(
                        Key={'email': email},
                        UpdateExpression="SET #s = :status, actualCheckOut = :outTime",
                        ExpressionAttributeNames={'#s': 'status'},
                        ExpressionAttributeValues={
                            ':status': 'CHECKED_OUT',
                            ':outTime': body.get('actualCheckOut', '')
                        }
                    )

                    room_num = str(body.get('roomNumber', '')).strip()
                    if not room_num:
                        guest_rec = guests_table.get_item(Key={'email': email}).get('Item', {})
                        room_num = str(guest_rec.get('roomNumber', '')).strip()

                    if room_num:
                        hk_table.put_item(Item={
                            'roomNumber': room_num,
                            'status': 'DIRTY',
                            'lastUpdated': int(time.time()),
                            'notes': 'Guest checked out; awaiting housekeeping'
                        })

                        open_folios = folios_table.scan(
                            FilterExpression='roomNumber = :r AND #s = :open',
                            ExpressionAttributeValues={':r': room_num, ':open': 'OPEN'},
                            ExpressionAttributeNames={'#s': 'status'}
                        ).get('Items', [])
                        for f in open_folios:
                            folios_table.update_item(
                                Key={'folioId': f['folioId']},
                                UpdateExpression='SET #s = :closed',
                                ExpressionAttributeNames={'#s': 'status'},
                                ExpressionAttributeValues={':closed': 'SETTLED'}
                            )

                elif body.get('roomNumber'):
                    new_room = str(body.get('roomNumber')).strip()
                    guests_table.update_item(
                        Key={'email': email},
                        UpdateExpression="SET roomNumber = :rm",
                        ExpressionAttributeValues={':rm': new_room}
                    )

                return send_response(200, {'message': 'Record updated successfully'})

        # =====================================================================
        # MODULE 2: DINING & ROOM SERVICE ORDERS (/pos)
        # =====================================================================
        elif '/pos' in path:
            if http_method == 'GET':
                items = pos_table.scan().get('Items', [])
                return send_response(200, items)

            elif http_method == 'POST':
                body = parse_body(event)
                room_num = str(body.get('roomNumber', '')).strip()
                items = body.get('items', [])
                total_amount = Decimal(str(body.get('totalAmount', '0.00')))
                order_id = f"ORD-{int(time.time())}"

                if not items or total_amount <= 0:
                    return send_response(400, {'error': 'Order items and positive totalAmount required'})

                order_item = {
                    'orderId': order_id,
                    'roomNumber': room_num,
                    'serviceType': body.get('serviceType', 'ROOM_SERVICE' if room_num else 'RESTAURANT_POS'),
                    'items': items,
                    'totalAmount': total_amount,
                    'staffId': body.get('staffId', 'POS-01'),
                    'timestamp': int(time.time())
                }
                pos_table.put_item(Item=order_item)

                if room_num:
                    open_folios = folios_table.scan(
                        FilterExpression='roomNumber = :r AND #s = :open',
                        ExpressionAttributeValues={':r': room_num, ':open': 'OPEN'},
                        ExpressionAttributeNames={'#s': 'status'}
                    ).get('Items', [])

                    if open_folios:
                        folio = open_folios[0]
                        item_summary = ", ".join(
                            [f"{i.get('name', 'Item')} (x{int(i.get('qty', 1))})" for i in items]
                        )
                        charge_entry = {
                            'chargeId': order_id,
                            'description': f"Order #{order_id} — {item_summary}",
                            'items': items,
                            'amount': total_amount,
                            'timestamp': int(time.time())
                        }
                        folios_table.update_item(
                            Key={'folioId': folio['folioId']},
                            UpdateExpression='SET charges = list_append(if_not_exists(charges, :empty), :c)',
                            ExpressionAttributeValues={':c': [charge_entry], ':empty': []}
                        )

                return send_response(200, {'message': 'Dining order recorded', 'orderId': order_id})

        # =====================================================================
        # MODULE 3: CONSOLIDATED GUEST BILL & GST RECEIPT (/folio)
        # =====================================================================
        elif '/folio' in path:
            if http_method == 'GET':
                params = event.get('queryStringParameters') or {}
                room_num = str(params.get('roomNumber', '')).strip()
                if not room_num:
                    return send_response(400, {'error': 'roomNumber query parameter required'})

                open_folios = folios_table.scan(
                    FilterExpression='roomNumber = :r AND #s = :open',
                    ExpressionAttributeValues={':r': room_num, ':open': 'OPEN'},
                    ExpressionAttributeNames={'#s': 'status'}
                ).get('Items', [])

                if not open_folios:
                    return send_response(404, {'error': f'No active bill found for Room {room_num}'})

                folio = open_folios[0]
                raw_charges = folio.get('charges', [])
                enriched_charges = []

                for c in raw_charges:
                    charge_copy = dict(c)
                    if not charge_copy.get('items') and charge_copy.get('chargeId'):
                        pos_rec = pos_table.get_item(Key={'orderId': charge_copy['chargeId']}).get('Item')
                        if pos_rec and pos_rec.get('items'):
                            charge_copy['items'] = pos_rec['items']
                    enriched_charges.append(charge_copy)

                pos_total = sum(Decimal(str(c.get('amount', '0.00'))) for c in enriched_charges)
                room_tariff = Decimal(str(folio.get('roomTariff', '0.00')))
                deposit = Decimal(str(folio.get('deposit', '0.00')))

                subtotal = room_tariff + pos_total
                tax = round(subtotal * Decimal('0.12'), 2)
                grand_total = subtotal + tax
                balance_due = grand_total - deposit

                return send_response(200, {
                    'folioId': folio['folioId'],
                    'roomNumber': room_num,
                    'guestName': folio.get('guestName', ''),
                    'guestEmail': folio.get('guestEmail', ''),
                    'roomTariff': room_tariff,
                    'charges': enriched_charges,
                    'posTotal': pos_total,
                    'subtotal': subtotal,
                    'tax': tax,
                    'grandTotal': grand_total,
                    'depositPaid': deposit,
                    'balanceDue': balance_due
                })

        # =====================================================================
        # MODULE 4: HOUSEKEEPING & ROOM CLEANING BOARD (/housekeeping)
        # =====================================================================
        elif '/housekeeping' in path:
            if http_method == 'GET':
                items = hk_table.scan().get('Items', [])
                return send_response(200, items)

            elif http_method == 'PUT':
                body = parse_body(event)
                room_num = str(body.get('roomNumber', '')).strip()
                if not room_num:
                    return send_response(400, {'error': 'roomNumber is required'})

                hk_table.put_item(Item={
                    'roomNumber': room_num,
                    'status': body.get('status', 'CLEAN'),
                    'staffId': body.get('staffId', 'HK-01'),
                    'notes': body.get('notes', ''),
                    'lastUpdated': int(time.time())
                })
                return send_response(200, {'message': f'Room {room_num} housekeeping updated'})

        # =====================================================================
        # MODULE 5: STAFF & SHIFTS (/employees)
        # =====================================================================
        elif '/employees' in path:
            if http_method == 'GET':
                items = emp_table.scan().get('Items', [])
                for item in items:
                    item.pop('pin', None)
                return send_response(200, items)

            elif http_method == 'POST':
                body = parse_body(event)
                action = body.get('action', 'CREATE')

                if action == 'LOGIN':
                    emp_id = str(body.get('employeeId', '')).strip().upper()
                    pin = str(body.get('pin', '')).strip()
                    emp = emp_table.get_item(Key={'employeeId': emp_id}).get('Item')
                    if not emp or str(emp.get('pin')) != pin:
                        return send_response(401, {'error': 'Invalid Staff ID or PIN'})
                    emp.pop('pin', None)
                    return send_response(200, {'message': 'Authenticated', 'employee': emp})

                emp_id = str(body.get('employeeId') or f"EMP-{int(time.time()) % 10000}").strip().upper()
                emp_table.put_item(Item={
                    'employeeId': emp_id,
                    'fullName': body.get('fullName', ''),
                    'role': body.get('role', 'FrontDesk'),
                    'shift': body.get('shift', 'Morning (07:00 - 15:30)'),
                    'phone': body.get('phone', ''),
                    'baseSalary': Decimal(str(body.get('baseSalary', '35000'))),
                    'pin': str(body.get('pin', '1234')),
                    'currentDuty': 'OFF_DUTY',
                    'attendanceLogs': [],
                    'status': 'ACTIVE'
                })
                return send_response(200, {'message': 'Staff member created', 'employeeId': emp_id})

            elif http_method == 'PUT':
                body = parse_body(event)
                emp_id = str(body.get('employeeId', '')).strip().upper()
                action = body.get('action', 'PUNCH_IN')
                log_entry = {
                    'type': action,
                    'timestamp': int(time.time()),
                    'dateTime': time.strftime('%Y-%m-%d %H:%M:%S')
                }
                emp_table.update_item(
                    Key={'employeeId': emp_id},
                    UpdateExpression='SET attendanceLogs = list_append(if_not_exists(attendanceLogs, :empty), :log), currentDuty = :duty',
                    ExpressionAttributeValues={
                        ':log': [log_entry],
                        ':empty': [],
                        ':duty': 'ON_DUTY' if action == 'PUNCH_IN' else 'OFF_DUTY'
                    }
                )
                return send_response(200, {'message': f'{action} recorded'})

        # =====================================================================
        # MODULE 6: SUPPLIES & STOCK CONTROL (/inventory)
        # =====================================================================
        elif '/inventory' in path:
            if http_method == 'GET':
                items = inv_table.scan().get('Items', [])
                return send_response(200, items)

            elif http_method == 'POST':
                body = parse_body(event)
                item_id = body.get('itemId') or f"INV-{int(time.time()) % 10000}"
                inv_table.put_item(Item={
                    'itemId': item_id,
                    'itemName': body.get('itemName', ''),
                    'category': body.get('category', 'Housekeeping'),
                    'quantity': int(body.get('quantity', 0)),
                    'minThreshold': int(body.get('minThreshold', 15)),
                    'unit': body.get('unit', 'pcs'),
                    'unitCost': Decimal(str(body.get('unitCost', '0.00') or '0.00')),
                    'supplier': body.get('supplier', '')
                })
                return send_response(200, {'message': 'Supply item saved', 'itemId': item_id})

            elif http_method == 'PUT':
                body = parse_body(event)
                item_id = body.get('itemId')
                delta = int(body.get('changeQty', 0))
                inv_table.update_item(
                    Key={'itemId': item_id},
                    UpdateExpression='SET quantity = quantity + :d',
                    ExpressionAttributeValues={':d': delta}
                )
                return send_response(200, {'message': 'Stock updated'})

            elif http_method == 'DELETE':
                params = event.get('queryStringParameters') or {}
                item_id = params.get('itemId')
                if not item_id:
                    return send_response(400, {'error': 'itemId query parameter required'})
                inv_table.delete_item(Key={'itemId': item_id})
                return send_response(200, {'message': 'Supply item deleted'})

        return send_response(405, {'error': f'Method {http_method} or path {path} not allowed'})

    except Exception as e:
        return send_response(500, {'error': str(e)})