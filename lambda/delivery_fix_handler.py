import json
import os
import logging
import boto3
import psycopg2
from datetime import date
from dateutil.relativedelta import relativedelta

# Global cache for secrets (persistent across Lambda invocations)
_secret_cache = {}
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# --- Configuration Constants (Confirmed Values) ---
FREE_DELIVERY_TYPE = 'base_fee'
FIX_USAGE_COUNT = 3
DB_REGION = 'ap-south-1' # Confirmed region for Secrets Manager

# --- Utility Functions ---

def get_db_credentials():
    """Retrieves and caches DB credentials from AWS Secrets Manager."""
    # SECRET_NAME is set via the CDK Environment variable
    secret_name = os.getenv('SECRET_NAME', 'omni-backend')
    
    if secret_name in _secret_cache:
        return _secret_cache[secret_name]

    try:
        client = boto3.client('secretsmanager', region_name=DB_REGION)
        response = client.get_secret_value(SecretId=secret_name)
        secret = json.loads(response['SecretString'])
        
        _secret_cache[secret_name] = secret
        return secret
    except Exception as e:
        logger.error(f"Error retrieving secret {secret_name}: {e}")
        # Raise a runtime error to halt execution and signal failure
        raise RuntimeError("Failed to retrieve database credentials.")


def connect_to_db(secret):
    """Establishes a connection to the PostgreSQL database using psycopg2."""
    try:
        conn = psycopg2.connect(
            host=secret['DB_HOST_PROXY'],
            port=5432,
            database=secret['DATABASE_NAME'],
            user=secret['DATABASE_USER'],
            password=secret['DATABASE_PASSWORD'],
            application_name="DeliveryFixApi"
        )
        return conn
    except Exception as e:
        logger.error(f"DB Connection Error: {e}")
        raise RuntimeError("Failed to connect to the database.")

# --- Core Business Logic ---

def handler(event, context):
    conn = None
    try:
        # Input: Extract phone number from API Gateway path
        phone_number = event['pathParameters']['phone_number']
        logger.info(f"Attempting fix for phone: {phone_number}")

        # Connect to DB
        db_credentials = get_db_credentials()
        conn = connect_to_db(db_credentials)
        cursor = conn.cursor()

        # Dates: Calculate the end of the current month
        today = date.today()
        end_of_month = today + relativedelta(day=31)
        
        # 1. Validation (tran.morepoints_tier)
        tier_query = """
        SELECT tier, subscription_status
        FROM tran.morepoints_tier 
        WHERE customer_number = %s
        ORDER BY month DESC
        LIMIT 1;
        """
        cursor.execute(tier_query, (phone_number,))
        tier_result = cursor.fetchone()

        if not tier_result or tier_result[0].lower() != 'diamond' or tier_result[1] != 'Y':
            cursor.close()
            conn.close()
            return {
                'statusCode': 403,
                'body': json.dumps({"status": "error", "message": "Customer is not an active DIAMOND member.", "code": "NOT_ELIGIBLE"})
            }
        
        # 2. Check (ecomapp_preprod.delivery_customerdiscount)
        check_query = """
        SELECT COUNT(*)
        FROM ecomapp_preprod.delivery_customerdiscount
        WHERE phone_number = %s
          AND type = %s
          AND start_date <= %s
          AND end_date >= %s;
        """
        cursor.execute(check_query, (phone_number, FREE_DELIVERY_TYPE, today, today))
        entry_count = cursor.fetchone()[0]

        if entry_count > 0:
             cursor.close()
             conn.close()
             return {
                 'statusCode': 200,
                 'body': json.dumps({"status": "success", "message": "Active delivery entry already exists. No fix needed.", "action": "NO_CHANGE_NEEDED"})
             }

        # 3. Fix (INSERT the missing entry)
        insert_query = """
        INSERT INTO ecomapp_preprod.delivery_customerdiscount 
        (phone_number, type, percent_val, start_date, end_date, usage)
        VALUES (%s, %s, %s, %s, %s, %s);
        """
        
        insert_values = (
            phone_number,
            FREE_DELIVERY_TYPE,
            100, # Assuming 100% is the correct discount value
            today,
            end_of_month,
            FIX_USAGE_COUNT
        )

        cursor.execute(insert_query, insert_values)
        conn.commit()

        # 4. Return Success Response
        return {
            'statusCode': 200,
            'body': json.dumps({
                "status": "success",
                "message": f"Missing entry successfully created for {phone_number}.",
                "action": "INSERTED_NEW_RECORD"
            })
        }

    except Exception as e:
        logger.error(f"Lambda Handler Error: {e}")
        # Rollback and clean up connection on error
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        
        return {
            'statusCode': 500,
            'body': json.dumps({"status": "error", "message": "An internal server error occurred.", "details": str(e)})
        }
    finally:
        if conn:
            conn.close()