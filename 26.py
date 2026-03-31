# monitor_and_test.py
import boto3
import time
import sys
import argparse

# --- Configuration ---
# These values should match your Terraform outputs or defaults
AWS_REGION = "us-east-1"  # Ensure this matches your Terraform region
PROJECT_NAME = "CloudMonitorSystem" # Ensure this matches your Terraform project_name variable

ASG_NAME = f"{PROJECT_NAME}-ASG"
ALB_NAME = f"{PROJECT_NAME}-ALB"
SNS_TOPIC_ARN_PREFIX = f"arn:aws:sns:{AWS_REGION}:" # Will be completed with account ID and topic name
# Example: arn:aws:sns:us-east-1:123456789012:CloudMonitorSystem-Alarms

# --- Boto3 Clients ---
ec2_client = boto3.client('ec2', region_name=AWS_REGION)
autoscaling_client = boto3.client('autoscaling', region_name=AWS_REGION)
elb_client = boto3.client('elbv2', region_name=AWS_REGION)
cloudwatch_client = boto3.client('cloudwatch', region_name=AWS_REGION)
sns_client = boto3.client('sns', region_name=AWS_REGION)

def get_account_id():
    """Retrieves the AWS account ID."""
    return boto3.client('sts', region_name=AWS_REGION).get_caller_identity().get('Account')

def get_full_sns_topic_arn():
    """Constructs the full SNS topic ARN."""
    account_id = get_account_id()
    return f"{SNS_TOPIC_ARN_PREFIX}{account_id}:{PROJECT_NAME}-Alarms"

def get_asg_details():
    """Fetches details about the Auto Scaling Group."""
    try:
        response = autoscaling_client.describe_auto_scaling_groups(
            AutoScalingGroupNames=[ASG_NAME]
        )
        if response['AutoScalingGroups']:
            return response['AutoScalingGroups'][0]
        return None
    except Exception as e:
        print(f"Error getting ASG details: {e}")
        return None

def get_alb_details():
    """Fetches details about the Application Load Balancer."""
    try:
        response = elb_client.describe_load_balancers(Names=[ALB_NAME])
        if response['LoadBalancers']:
            return response['LoadBalancers'][0]
        return None
    except Exception as e:
        print(f"Error getting ALB details: {e}")
        return None

def get_cloudwatch_alarms_status():
    """Fetches the status of relevant CloudWatch alarms."""
    try:
        response = cloudwatch_client.describe_alarms(
            AlarmNames=[
                f"{PROJECT_NAME}-SystemStatusCheckFailed",
                f"{PROJECT_NAME}-InstanceStatusCheckFailed",
                f"{PROJECT_NAME}-CPU-High",
                f"{PROJECT_NAME}-CPU-Low"
            ]
        )
        return response['MetricAlarms']
    except Exception as e:
        print(f"Error getting CloudWatch alarm status: {e}")
        return []

def display_status():
    """Displays the current status of the deployed infrastructure."""
    print("\n--- Current Infrastructure Status ---")
    
    asg = get_asg_details()
    if asg:
        print(f"\nAuto Scaling Group: {asg['AutoScalingGroupName']}")
        print(f"  Desired/Min/Max Capacity: {asg['DesiredCapacity']}/{asg['MinSize']}/{asg['MaxSize']}")
        print("  Instances:")
        if asg['Instances']:
            for instance in asg['Instances']:
                print(f"    - ID: {instance['InstanceId']}, Health: {instance['HealthStatus']}, Lifecycle: {instance['LifecycleState']}")
                # Get public IP for easier access
                instance_details = ec2_client.describe_instances(InstanceIds=[instance['InstanceId']])['Reservations'][0]['Instances'][0]
                public_ip = instance_details.get('PublicIpAddress', 'N/A')
                print(f"      Public IP: {public_ip}")
        else:
            print("    No instances currently running in ASG.")
    else:
        print(f"Auto Scaling Group '{ASG_NAME}' not found.")

    alb = get_alb_details()
    if alb:
        print(f"\nApplication Load Balancer: {alb['LoadBalancerName']}")
        print(f"  DNS Name: {alb['DNSName']}")
        print(f"  State: {alb['State']['Code']}")
        print(f"  Access URL: http://{alb['DNSName']}")
    else:
        print(f"Application Load Balancer '{ALB_NAME}' not found.")

    alarms = get_cloudwatch_alarms_status()
    if alarms:
        print("\nCloudWatch Alarms:")
        for alarm in alarms:
            print(f"  - {alarm['AlarmName']}: {alarm['StateValue']} (Reason: {alarm['StateReason']})")
    else:
        print("No CloudWatch alarms found or an error occurred.")

    print("\n--- End Status Report ---")

def simulate_failure():
    """Terminates a random instance in the ASG to simulate a failure."""
    asg = get_asg_details()
    if not asg or not asg['Instances']:
        print("No running instances found in the ASG to terminate.")
        return

    running_instances = [
        inst for inst in asg['Instances'] 
        if inst['LifecycleState'] == 'InService' and inst['HealthStatus'] == 'Healthy'
    ]

    if not running_instances:
        print("No healthy instances found to terminate. Waiting for instances to become healthy...")
        time.sleep(30)
        asg = get_asg_details() # Retry after a short wait
        running_instances = [
            inst for inst in asg['Instances'] 
            if inst['LifecycleState'] == 'InService' and inst['HealthStatus'] == 'Healthy'
        ]
        if not running_instances:
            print("Still no healthy instances. Cannot simulate failure.")
            return

    instance_to_terminate = running_instances[0]['InstanceId'] # Pick the first one
    print(f"\nSimulating failure: Terminating instance {instance_to_terminate}...")
    try:
        ec2_client.terminate_instances(InstanceIds=[instance_to_terminate])
        print(f"Instance {instance_to_terminate} termination initiated.")
        print("The Auto Scaling Group should detect this failure and launch a new instance.")
        print("Monitor the ASG status and CloudWatch alarms for changes.")
    except Exception as e:
        print(f"Error terminating instance {instance_to_terminate}: {e}")

def set_asg_capacity(new_capacity: int):
    """Manually sets the desired capacity of the Auto Scaling Group."""
    asg = get_asg_details()
    if not asg:
        print(f"Auto Scaling Group '{ASG_NAME}' not found.")
        return

    min_size = asg['MinSize']
    max_size = asg['MaxSize']

    if not (min_size <= new_capacity <= max_size):
        print(f"Error: Desired capacity {new_capacity} is outside the allowed range [{min_size}-{max_size}].")
        return

    print(f"\nSetting desired capacity of ASG '{ASG_NAME}' to {new_capacity}...")
    try:
        autoscaling_client.set_desired_capacity(
            AutoScalingGroupName=ASG_NAME,
            DesiredCapacity=new_capacity,
            HonorCooldown=False # Force immediate change
        )
        print(f"Desired capacity updated to {new_capacity}. ASG will adjust instances accordingly.")
    except Exception as e:
        print(f"Error setting ASG desired capacity: {e}")

def subscribe_email_to_sns():
    """Subscribes the admin email to the SNS topic for alarms."""
    topic_arn = get_full_sns_topic_arn()
    admin_email = input(f"Enter the email address to subscribe to '{topic_arn}' (this should match your Terraform 'admin_email' variable): ")
    
    if not admin_email:
        print("Email cannot be empty. Aborting subscription.")
        return

    print(f"Attempting to subscribe '{admin_email}' to SNS topic '{topic_arn}'...")
    try:
        response = sns_client.subscribe(
            TopicArn=topic_arn,
            Protocol='email',
            Endpoint=admin_email
        )
        print(f"Subscription request sent. You MUST confirm the subscription via the email sent to '{admin_email}'.")
        print(f"Subscription ARN: {response['SubscriptionArn']}")
    except Exception as e:
        print(f"Error subscribing email: {e}")

def main():
    parser = argparse.ArgumentParser(
        description="Monitor and test your AWS Cloud Monitoring System.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "action",
        choices=["status", "simulate-failure", "set-capacity", "subscribe-email"],
        help="""
        status: Display the current status of ASG, ALB, and CloudWatch alarms.
        simulate-failure: Terminate a random healthy EC2 instance in the ASG to test auto-remediation.
        set-capacity <number>: Manually adjust the desired capacity of the ASG.
        subscribe-email: Subscribe an email address to the SNS topic (requires confirmation via email).
        """
    )
    parser.add_argument(
        "capacity_value",
        type=int,
        nargs='?', # Optional argument
        help="Required for 'set-capacity' action: the new desired instance count."
    )

    args = parser.parse_args()

    if args.action == "status":
        display_status()
    elif args.action == "simulate-failure":
        simulate_failure()
    elif args.action == "set-capacity":
        if args.capacity_value is None:
            print("Error: 'set-capacity' action requires a numerical value for desired capacity.")
            sys.exit(1)
        set_asg_capacity(args.capacity_value)
    elif args.action == "subscribe-email":
        subscribe_email_to_sns()

if __name__ == "__main__":
    main()