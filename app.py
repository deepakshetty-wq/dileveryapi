#!/usr/bin/env python3
import aws_cdk as cdk
from aws_cdk import aws_ec2 as ec2
from deliveryapi.deliveryapi_stack import DeliveryApiStack

# ====================================================================
# !!! 🛑 ACTION REQUIRED: REPLACE THESE PLACEHOLDERS WITH REAL VALUES 🛑 !!!
# ====================================================================

# 1. Your AWS Account ID (12-digit number) - FILLED
ACCOUNT_ID = "174241535978"
REGION = "ap-south-1" 

# 2. The VPC ID where your RDS/Proxy is located
VPC_ID = "vpc-1234567890abcdef0"  # <--- REPLACE with your real VPC ID

# 3. The Security Group ID that has access to your RDS/Proxy
DB_SG_ID = "sg-0fedcba9876543210" # <--- REPLACE with your real Security Group ID

# 4. **NEW REQUIREMENT:** Subnet IDs
# You must find the Private Subnet IDs associated with the VPC above.
# Example: PRIVATE_SUBNET_IDS = ["subnet-a1b2", "subnet-c3d4"]
PRIVATE_SUBNET_IDS = ["subnet-020d53c8be4cc29f3", "subnet-042e99b064a535982"] # <--- REPLACE with your real Private Subnet IDs!

# Define the environment for deployment
ENV = cdk.Environment(account=ACCOUNT_ID, region=REGION)

# ====================================================================


app = cdk.App()

# --- Resource Definition (Local Lookup) ---
# FIX APPLIED: Using from_vpc_attributes avoids the AWS API call and the ValidationError.
vpc = ec2.Vpc.from_vpc_attributes(
    app, 
    "VPC",
    vpc_id=VPC_ID,
    availability_zones=cdk.Fn.get_azs(),
    private_subnet_ids=PRIVATE_SUBNET_IDS
)

# 2. Look up the existing Security Group
# We still need a security group ID lookup, but this one is generally less problematic than VPC lookup
db_security_group = ec2.SecurityGroup.from_security_group_id(
    app, 
    "DBSecurityGroupLookup", 
    security_group_id=DB_SG_ID
)

# --- Stack Instantiation ---
DeliveryApiStack(app, "DeliveryApiStack",
    vpc=vpc,
    db_security_group=db_security_group,
    env=ENV,
    tags={"Project": "DeliveryFixAPI"}
)

app.synth()
