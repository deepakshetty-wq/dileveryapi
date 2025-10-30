# dileveryapi
This Lambda API fixes missing free delivery for active Diamond members. 
It uses AWS Secrets Manager for secure DB access, validates membership in tran.morepoints_tier, and checks ecomapp_preprod.delivery_customerdiscount. 
If eligible and missing, it inserts the record; otherwise, it ensures idempotency by returning "No Change Needed."
