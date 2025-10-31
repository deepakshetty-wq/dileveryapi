from aws_cdk import (
    Stack,
    aws_lambda as _lambda,
    aws_apigateway as apigw,
    aws_iam as iam,
    aws_secretsmanager as secretsmanager,
    aws_ec2 as ec2,  # Required for VPC and Security Group
    Duration,
)
from constructs import Construct

class DeliveryapiStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # The code that defines your stack goes here

        # example resource
        # queue = sqs.Queue(
        #     self, "DeliveryapiQueue",
        #     visibility_timeout=Duration.seconds(300),
        # )

class DeliveryApiStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, vpc: ec2.IVpc, db_security_group: ec2.ISecurityGroup, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # The name of the secret the Lambda function will fetch
        SECRET_NAME = "omni-backend" 

        # 1. Define the Lambda Execution Role
        lambda_role = iam.Role(
            self, "DeliveryFixLambdaRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            # Grant access for Lambda to operate within a VPC and log to CloudWatch
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaVPCAccessExecutionRole")
            ]
        )
        
        # Grant read access to the specific secret
        secret = secretsmanager.Secret.from_secret_name_v2(
            self, "DBSecretLookup", SECRET_NAME
        )
        secret.grant_read(lambda_role) # Attach the necessary secretsmanager:GetSecretValue permission

        # 2. Define the Lambda Function
        delivery_fix_lambda = _lambda.Function(self, "DeliveryFixHandler",
            runtime=_lambda.Runtime.PYTHON_3_12, 
            code=_lambda.Code.from_asset("lambda"), # Code is sourced from the 'lambda' directory
            handler="delivery_fix_handler.handler",
            role=lambda_role,
            timeout=Duration.seconds(30), 
            # --- CRITICAL VPC CONFIGURATION ---
            vpc=vpc, 
            security_groups=[db_security_group],
            environment={
                "SECRET_NAME": SECRET_NAME # Environment variable for the Lambda code
            }
        )

        # 3. Define the API Gateway
        api = apigw.RestApi(
            self, "DeliveryFixApi",
            rest_api_name="DeliveryAPI-FixService",
            description="API to correct missing More+ free delivery entries.",
        )

        # Define the resource path: /delivery-fee-fix/{phone_number}
        fix_resource = api.root.add_resource("delivery-fee-fix").add_resource("{phone_number}")

        # Integrate the Lambda function with the PATCH method
        delivery_integration = apigw.LambdaIntegration(delivery_fix_lambda)
        
        fix_resource.add_method(
            "PATCH", # PATCH is appropriate for a correction/update action
            delivery_integration
        )