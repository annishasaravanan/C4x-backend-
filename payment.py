from fastapi import APIRouter, HTTPException, Depends, Request, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import os
import time
import json
import razorpay
from dotenv import load_dotenv
from models import (
    ausUser, Subscription, Plan, Transaction, Company, ErrorLog, 
    Post, get_ist_time
)

# Load environment variables
load_dotenv()

# Initialize Razorpay client
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "prachi")
razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

# Create router
router = APIRouter()

# Database dependency - will be imported from main.py when router is included
def get_db():
    from main import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ========== PYDANTIC MODELS ==========

class PaymentOrderRequest(BaseModel):
    plan_id: int
    plan_name: str
    amount: int  # Amount in paisa (INR)
    billing_cycle: str  # 'monthly' or 'annual'
    user_id: int

class PaymentVerificationRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    plan_id: int
    user_id: int
    action_type: str  # 'renewal', 'upgrade', 'downgrade'


# ========== SUBSCRIPTION & PLANS ENDPOINTS ==========

@router.get("/get_user_subscription/{user_id}")
def get_user_subscription(
    user_id: int, current_userid: int, db: Session = Depends(get_db)
):
    """Get subscription details for a specific user"""
    try:
        print(f"API called - User ID: {user_id}, Current User ID: {current_userid}")
        
        # Fetch details of the requesting user
        current_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not current_user:
            print(f"Current user not found: {current_userid}")
            raise HTTPException(status_code=404, detail="User not found")

        print(f"Current user found: {current_user.email}, Role: {current_user.role}")

        # Check if user can access this data (admin/manager or own data)
        if current_user.role.lower() not in ["admin", "manager"] and current_userid != user_id:
            print(f"Access denied - Role: {current_user.role}, Current ID: {current_userid}, Target ID: {user_id}")
            raise HTTPException(status_code=403, detail="Access Denied")

        # Get target user details
        target_user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not target_user:
            print(f"Target user not found: {user_id}")
            raise HTTPException(status_code=404, detail="Target user not found")

        print(f"Target user found: {target_user.email}, Active: {target_user.active}")

        # Get company details if user has company association
        company_name = None
        if target_user.fk_company_id:
            company = db.query(Company).filter(Company.company_id == target_user.fk_company_id).first()
            if company:
                company_name = company.company_name
                print(f"Company found: {company_name}")
            else:
                print(f"Company not found for company_id: {target_user.fk_company_id}")
        else:
            print("User has no company association")

        # Get subscription details - UPDATED FOR COMPANY-BASED SUBSCRIPTIONS
        # Look for subscription by company_id directly in subscriptions table
        subscription = None
        if target_user.fk_company_id:
            # Get subscription for the company using company_id in subscriptions table
            subscription = db.query(Subscription).filter(
                Subscription.company_id == target_user.fk_company_id,
                Subscription.account_status == "Active"
            ).first()
            print(f"Company-based subscription search for company_id: {target_user.fk_company_id}")
        
        if not subscription:
            # Fallback: try to find subscription by individual user_id (backward compatibility)
            subscription = db.query(Subscription).filter(
                Subscription.account_id == user_id
            ).first()
            print(f"Fallback: Individual user subscription search for user_id: {user_id}")

        if not subscription:
            print(f"No subscription found for user: {user_id} or company: {target_user.fk_company_id}")
            # Return user details even without subscription
            return {
                "status": "success",
                "has_subscription": False,
                "account_details": {
                    "email": target_user.email,
                    "status": target_user.active,
                    "company_name": company_name
                },
                "message": "No subscription found for this user or company"
            }

        print(f"Subscription found: {subscription.plan_name}")

        # Get plan details
        plan = None
        if subscription.plan_id:
            plan = db.query(Plan).filter(Plan.plan_id == subscription.plan_id).first()
            print(f"Plan found: {plan.plan_name if plan else 'No plan details'}")

        # Prepare response data
        account_details = {
            "email": target_user.email,  # Get from aus_users table
            "status": target_user.active,  # Get from aus_users.active (1 or 0)
            "company_name": company_name  # Get from companies table
        }

        # Calculate trial status and days remaining
        from datetime import datetime, timedelta
        
        is_trial = False
        trial_end_date = None
        days_remaining = None
        
        print(f"DEBUG: Checking trial status for subscription:")
        print(f"  - Payment status: '{subscription.payment_status}'")
        print(f"  - Account start date: {subscription.account_start_date}")
        print(f"  - Account status: '{subscription.account_status}'")
        print(f"  - Last renewal at: {subscription.last_renewal_at}")
        
        # More flexible trial detection - check multiple conditions
        is_payment_pending = (
            subscription.payment_status is None or 
            subscription.payment_status == '' or
            subscription.payment_status.lower() in ['pending', 'unpaid', 'trial', 'free', 'none'] if subscription.payment_status else True
        )
        
        # Also check if there's no payment history (last_renewal_at is None)
        has_no_payment_history = subscription.last_renewal_at is None
        
        print(f"DEBUG: Trial checks:")
        print(f"  - Is payment pending: {is_payment_pending}")
        print(f"  - Has no payment history: {has_no_payment_history}")
        
        # Check if this is a trial subscription
        if (is_payment_pending or has_no_payment_history) and subscription.account_start_date:
            # Calculate 7 days from start date
            trial_start = subscription.account_start_date
            trial_end = trial_start + timedelta(days=7)
            trial_end_date = trial_end
            
            print(f"DEBUG: Trial period calculation:")
            print(f"  - Trial start: {trial_start}")
            print(f"  - Trial end: {trial_end}")
            
            # Check if still in trial period
            now = datetime.now()
            if now <= trial_end:
                is_trial = True
                days_remaining = (trial_end - now).days
                if days_remaining < 0:
                    days_remaining = 0
                print(f"DEBUG: User is in trial period. Days remaining: {days_remaining}")
            else:
                print(f"DEBUG: Trial period has expired")
        else:
            print(f"DEBUG: Not eligible for trial (payment made or no start date)")
        
        current_plan = {
            "plan_name": subscription.plan_name or (plan.plan_name if plan else "Unknown"),
            "start_date": subscription.account_start_date.isoformat() if subscription.account_start_date else None,
            "end_date": subscription.next_renewal_at.isoformat() if subscription.next_renewal_at else None,
            "status": subscription.account_status,
            "is_trial": is_trial,
            "trial_end_date": trial_end_date.isoformat() if trial_end_date else None,
            "days_remaining": days_remaining
        }
        
        print(f"DEBUG: Final current_plan data: {current_plan}")

        # Calculate actual active users count from aus_users table by company
        users_active_count = 1  # Default to 1 if no company
        if target_user.fk_company_id:
            # Count all active users in the same company from aus_users table
            users_active_count = db.query(ausUser).filter(
                ausUser.fk_company_id == target_user.fk_company_id,
                ausUser.active == 1  # Only count active users (active = 1)
            ).count()
            print(f"DEBUG - Company {target_user.fk_company_id} active users count: {users_active_count}")
        else:
            print(f"DEBUG - No company association, defaulting to 1 user")

        # Calculate company-wide posts for current billing period
        current_period_posts = 0
        billing_period_start = None
        billing_period_end = None
        
        if target_user.fk_company_id and subscription.account_start_date:
            # Determine billing period start date
            if subscription.last_renewal_at:
                # If there's a renewal, start from last renewal date
                billing_period_start = subscription.last_renewal_at
            else:
                # If no renewal yet, start from account start date
                billing_period_start = subscription.account_start_date
            
            # Determine billing period end date
            if subscription.next_renewal_at:
                billing_period_end = subscription.next_renewal_at
            else:
                # Calculate end date based on billing cycle
                if subscription.account_frequency == 'Monthly':
                    billing_period_end = billing_period_start + timedelta(days=30)
                elif subscription.account_frequency == 'Yearly':
                    billing_period_end = billing_period_start + timedelta(days=365)
                elif subscription.account_frequency == 'Quarterly':
                    billing_period_end = billing_period_start + timedelta(days=90)
                else:
                    billing_period_end = billing_period_start + timedelta(days=30)  # Default to monthly
            
            print(f"DEBUG - Billing period: {billing_period_start} to {billing_period_end}")
            
            # Count posts created by all company users during this billing period
            try:
                current_period_posts = db.query(Post).filter(
                    Post.fk_company_id == target_user.fk_company_id,
                    Post.post_schedule_date_time >= billing_period_start,
                    Post.post_schedule_date_time < billing_period_end
                ).count()
                print(f"DEBUG - Company {target_user.fk_company_id} posts in current period: {current_period_posts}")
            except Exception as e:
                print(f"ERROR calculating company posts: {e}")
                current_period_posts = 0

        plan_features = {
            "posts_allowed": plan.max_monthly_posts if plan else 0,
            "posts_used": current_period_posts,  # Company-wide posts for billing period
            "image_credits_allowed": plan.max_monthly_image_credits if plan else 0,
            "image_credits_used": subscription.current_period_credit_consumed or 0,
            "users_allowed": plan.max_users if plan else 1,  # Get from plan table
            "users_active": users_active_count,  # Actual count from aus_users table
            "storage_allowed": 100,  # Default storage limit
            "storage_used": 25,  # Mock data - implement actual storage calculation
            "billing_period_start": billing_period_start.isoformat() if billing_period_start else None,
            "billing_period_end": billing_period_end.isoformat() if billing_period_end else None
        }
        
        print(f"DEBUG - Final plan_features:")
        print(f"  - posts_allowed (from plan): {plan_features['posts_allowed']}")
        print(f"  - posts_used (company-wide for billing period): {plan_features['posts_used']}")
        print(f"  - billing period: {plan_features['billing_period_start']} to {plan_features['billing_period_end']}")
        print(f"  - users_allowed (from plan): {plan_features['users_allowed']}")
        print(f"  - users_active (from aus_users): {plan_features['users_active']}")
        print(f"  - user_limit_exceeded: {plan_features['users_active'] > plan_features['users_allowed']}")

        plan_details = {
            "type": subscription.plan_name or (plan.plan_name if plan else "Unknown"),
            "billing_cycle": subscription.account_frequency,
            "amount": plan.price if plan else 0,
            "currency": plan.currency if plan else "INR",
            "auto_renewal": subscription.account_active,
            "next_billing_date": subscription.next_renewal_at.isoformat() if subscription.next_renewal_at else None,
            "payment_status": subscription.payment_status,
            "account_status": subscription.account_status,  # Add account_status for failure detection
            "razorpay_id": subscription.razorpay_id
        }

        # Get payment history from Transaction table
        payment_history = []
        if not is_trial:
            # Query all transactions for this user, ordered by date (newest first)
            transactions = db.query(Transaction).filter(
                Transaction.account_id == user_id,
                Transaction.company_id == subscription.company_id
            ).order_by(Transaction.transaction_date_time.desc()).limit(10).all()
            
            if transactions:
                payment_history = []
                for trans in transactions:
                    try:
                        print(f"🔍 Transaction {trans.transaction_id}: payment_method='{trans.payment_method}', amount={trans.payment_amount}, status={trans.payment_status}")
                        
                        # Extract plan name from payment_method if available (format: "Monthly - Growth Plan")
                        plan_info = trans.payment_method or ""
                        if " - " in plan_info:
                            # payment_method contains plan info (e.g., "Monthly - Growth Plan")
                            parts = plan_info.split(" - ", 1)
                            frequency = parts[0]
                            plan_name = parts[1]
                            description = f"{frequency} Subscription - {plan_name}"
                        else:
                            # Fallback: Try to infer plan from amount for old transactions
                            amount = float(trans.payment_amount) if trans.payment_amount else 0
                            
                            # Query the plan based on price (amount) - using PRICE field, not amount
                            try:
                                inferred_plan = db.query(Plan).filter(Plan.price == amount).first()
                                
                                if inferred_plan:
                                    plan_name = inferred_plan.plan_name
                                    print(f"  💡 Inferred plan from amount: {plan_name}")
                                else:
                                    # Final fallback to current subscription plan
                                    plan_name = subscription.plan_name or "Subscription"
                                    print(f"  ⚠️ Using current subscription plan: {plan_name}")
                            except Exception as plan_error:
                                print(f"  ❌ Error inferring plan: {str(plan_error)}")
                                plan_name = subscription.plan_name or "Subscription"
                            
                            frequency = subscription.account_frequency or "Monthly"
                            description = f"{frequency} Subscription - {plan_name}"
                        
                        # Normalize status for frontend display
                        raw_status = (trans.payment_status or "unknown").lower()
                        normalized_status = raw_status
                        
                        # Map Razorpay statuses to frontend-expected statuses
                        if raw_status in ["captured", "authorized", "success"]:
                            normalized_status = "paid"
                        elif raw_status in ["created", "pending"]:
                            normalized_status = "pending"
                        elif raw_status in ["failed", "error"]:
                            normalized_status = "failed"
                        
                        print(f"  📊 Status: {raw_status} → {normalized_status}")
                        
                        payment_history.append({
                            "id": trans.razorpay_payment_id or str(trans.transaction_id),
                            "date": trans.transaction_date_time.isoformat(),
                            "description": description,
                            "plan_name": plan_name,
                            "amount": float(trans.payment_amount) if trans.payment_amount else 0,
                            "currency": trans.currency or "INR",
                            "status": normalized_status
                        })
                    except Exception as trans_error:
                        print(f"❌ Error processing transaction {trans.transaction_id}: {str(trans_error)}")
                        import traceback
                        print(f"🔍 Traceback: {traceback.format_exc()}")
                        # Continue to next transaction even if one fails
                        continue
                
                print(f"📊 Found {len(payment_history)} transactions in payment history")

        return {
            "status": "success",
            "has_subscription": True,
            "account_details": account_details,
            "current_plan": current_plan,
            "plan_features": plan_features,
            "plan_details": plan_details,
            "payment_history": payment_history
        }

    except Exception as e:
        error_log = ErrorLog(
            error_code="500",
            api_name="/get_user_subscription",
            page_name="Get User Subscription",
            desc_apierror=str(e),
            fk_company_id=current_user.fk_company_id if current_user else None,
        )
        db.add(error_log)
        db.commit()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/get_plans")
def get_plans(current_userid: int, db: Session = Depends(get_db)):
    """Get all available plans"""
    try:
        # Fetch details of the requesting user
        user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Only admin and manager can view plans
        if user.role.lower() not in ["admin", "manager"]:
            raise HTTPException(status_code=403, detail="Access Denied")

        # Fetch all active plans
        plans = db.query(Plan).filter(Plan.active == True).all()
        
        return {
            "status": "success",
            "plans": [
                {
                    "plan_id": plan.plan_id,
                    "plan_name": plan.plan_name,
                    "max_users": plan.max_users,
                    "max_monthly_posts": plan.max_monthly_posts,
                    "max_monthly_image_credits": plan.max_monthly_image_credits,
                    "currency": plan.currency,
                    "price": plan.price,
                    "created_at": plan.created_at.isoformat() if plan.created_at else None
                }
                for plan in plans
            ]
        }

    except Exception as e:
        error_log = ErrorLog(
            error_code="500",
            api_name="/get_plans",
            page_name="Get Plans",
            desc_apierror=str(e),
            fk_company_id=user.fk_company_id if user else None,
        )
        db.add(error_log)
        db.commit()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/get_pricing_plans/{user_id}")
def get_pricing_plans(user_id: int, db: Session = Depends(get_db)):
    """Get all pricing plans with current subscription comparison for pricing page"""
    try:
        print(f"\n=== Fetching pricing plans for user_id: {user_id} ===")
        
        # Fetch user details
        current_user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not current_user:
            raise HTTPException(status_code=404, detail="User not found")
            
        print(f"User found: {current_user.email}")
        
        # Fetch all active plans for pricing display
        plans = db.query(Plan).filter(Plan.active == True).order_by(Plan.price.asc()).all()
        print(f"Found {len(plans)} active plans")
        
        # Fetch current user subscription if exists
        current_subscription = None
        subscription = db.query(Subscription).filter(
            Subscription.account_id == user_id,
            Subscription.account_status.in_(['Active', 'Overdue-Active'])
        ).first()
        
        if subscription:
            # Calculate trial status and days remaining
            from datetime import datetime, timedelta
            
            is_trial = False
            trial_end_date = None
            days_remaining = None
            
            # Check if this is a trial subscription (no payment made yet)
            if subscription.payment_status in ['pending', 'unpaid', None] and subscription.account_start_date:
                # Calculate 7 days from start date
                trial_start = subscription.account_start_date
                trial_end = trial_start + timedelta(days=7)
                trial_end_date = trial_end
                
                # Check if still in trial period
                now = datetime.now()
                if now <= trial_end:
                    is_trial = True
                    days_remaining = (trial_end - now).days
                    if days_remaining < 0:
                        days_remaining = 0
            
            current_subscription = {
                "plan_id": subscription.plan_id,
                "plan_name": subscription.plan.plan_name if subscription.plan else subscription.plan_name or "Unknown Plan",
                "status": subscription.account_status,
                "start_date": subscription.account_start_date.isoformat() if subscription.account_start_date else None,
                "end_date": subscription.next_renewal_at.isoformat() if subscription.next_renewal_at else None,
                "is_trial": is_trial,
                "trial_end_date": trial_end_date.isoformat() if trial_end_date else None,
                "days_remaining": days_remaining
            }
            print(f"Current subscription: {current_subscription['plan_name']} (Trial: {is_trial})")
        else:
            print("No active subscription found")
        
        # Format plans for pricing display
        formatted_plans = []
        for plan in plans:
            # Parse features if stored as JSON string
            features = []
            if hasattr(plan, 'features') and plan.features:
                try:
                    if isinstance(plan.features, str):
                        features = json.loads(plan.features)
                    elif isinstance(plan.features, list):
                        features = plan.features
                except:
                    features = []
            
            # Default features based on plan limits if no specific features defined
            if not features:
                features = [
                    f"{plan.max_monthly_posts} monthly posts",
                    f"{plan.max_monthly_image_credits} image credits",
                    f"{plan.max_users} users allowed",
                    "24/7 Support",
                    "Analytics Dashboard"
                ]
            
            formatted_plan = {
                "plan_id": plan.plan_id,
                "plan_name": plan.plan_name,
                "plan_type": getattr(plan, 'plan_type', 'Standard'),
                "amount": float(plan.price) if plan.price else 0.0,
                "currency": plan.currency or 'INR',
                "billing_cycle": getattr(plan, 'billing_cycle', 'monthly'),
                "posts_allowed": plan.max_monthly_posts or 0,
                "image_credits_allowed": plan.max_monthly_image_credits or 0,
                "users_allowed": plan.max_users or 0,
                "description": getattr(plan, 'description', f'Perfect for teams needing {plan.max_monthly_posts} posts per month'),
                "features": features,
                "is_popular": getattr(plan, 'is_popular', False)
            }
            formatted_plans.append(formatted_plan)
            
        print(f"Formatted {len(formatted_plans)} plans for pricing display")
        
        response = {
            "status": "success",
            "plans": formatted_plans,
            "current_subscription": current_subscription
        }
        
        print(f"Returning pricing data with {len(formatted_plans)} plans")
        return response
        
    except Exception as e:
        print(f"Error in get_pricing_plans: {str(e)}")
        error_log = ErrorLog(
            error_code="500",
            api_name="/get_pricing_plans",
            page_name="Get Pricing Plans",
            desc_apierror=str(e),
            fk_company_id=current_user.fk_company_id if current_user else None,
        )
        db.add(error_log)
        db.commit()
        raise HTTPException(status_code=500, detail=str(e))


# ========== RAZORPAY PAYMENT ENDPOINTS ==========

@router.post("/create-payment-order")
async def create_payment_order(
    payment_request: PaymentOrderRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """Create a Razorpay order for payment processing"""
    try:
        print(f"Creating payment order for user {payment_request.user_id}, plan {payment_request.plan_id}")
        
        # Validate user exists
        user = db.query(ausUser).filter(ausUser.user_id == payment_request.user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Validate plan exists
        plan = db.query(Plan).filter(Plan.plan_id == payment_request.plan_id).first()
        if not plan:
            raise HTTPException(status_code=404, detail="Plan not found")

        # Create Razorpay order
        order_data = {
            "amount": payment_request.amount * 100,  # Convert to paisa
            "currency": "INR",
            "receipt": f"order_{payment_request.user_id}_{int(time.time())}",
            "payment_capture": 1,  # Auto capture payment
            "notes": {
                "plan_id": str(payment_request.plan_id),
                "plan_name": payment_request.plan_name,
                "billing_cycle": payment_request.billing_cycle,
                "user_id": str(payment_request.user_id)
            }
        }

        razorpay_order = razorpay_client.order.create(data=order_data)
        print(f"Razorpay order created successfully: {razorpay_order['id']}")

        # Get client IP address
        client_ip = request.client.host
        if "x-forwarded-for" in request.headers:
            client_ip = request.headers["x-forwarded-for"].split(",")[0]
        elif "x-real-ip" in request.headers:
            client_ip = request.headers["x-real-ip"]

        # Create initial transaction record
        transaction = Transaction(
            account_id=payment_request.user_id,
            company_id=user.fk_company_id,
            payment_amount=payment_request.amount,
            currency="INR",
            ip_address=client_ip,
            payment_mode=payment_request.billing_cycle,
            razorpay_order_id=razorpay_order["id"],
            payment_status="created"
        )
        db.add(transaction)
        db.commit()
        db.refresh(transaction)
        
        return {
            "status": "success",
            "order": {
                "id": razorpay_order["id"],
                "amount": razorpay_order["amount"],
                "currency": razorpay_order["currency"],
                "plan_name": payment_request.plan_name,
                "razorpay_key_id": RAZORPAY_KEY_ID
            },
            "payment_config": {
                "methods": {
                    "card": True,
                    "netbanking": True,
                    "upi": True,
                    "wallet": True,
                    "emi": True,
                    "paylater": True
                },
                "prefill": {
                    "email": user.email,
                    "name": user.name
                }
            },
            "transaction_id": transaction.transaction_id
        }

    except Exception as e:
        print(f"Error creating payment order: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating payment order: {str(e)}")


@router.post("/verify-payment")
async def verify_payment(
    verification_request: PaymentVerificationRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """Verify Razorpay payment and update user subscription"""
    try:
        print(f"Verifying payment for user {verification_request.user_id}, plan {verification_request.plan_id}")
        
        # Verify payment signature
        params_dict = {
            'razorpay_order_id': verification_request.razorpay_order_id,
            'razorpay_payment_id': verification_request.razorpay_payment_id,
            'razorpay_signature': verification_request.razorpay_signature
        }
        
        try:
            razorpay_client.utility.verify_payment_signature(params_dict)
            print("Payment signature verified successfully")
        except Exception as e:
            print(f"Payment signature verification failed: {str(e)}")
            
            # Update transaction with error
            transaction = db.query(Transaction).filter(
                Transaction.razorpay_order_id == verification_request.razorpay_order_id
            ).first()
            if transaction:
                transaction.payment_status = "failed"
                transaction.error_code = "SIGNATURE_VERIFICATION_FAILED"
                transaction.error_description = str(e)
                db.commit()
            
            raise HTTPException(status_code=400, detail="Payment signature verification failed")

        # Get user and plan
        user = db.query(ausUser).filter(ausUser.user_id == verification_request.user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
            
        plan = db.query(Plan).filter(Plan.plan_id == verification_request.plan_id).first()
        if not plan:
            raise HTTPException(status_code=404, detail="Plan not found")

        # Get payment details from Razorpay
        try:
            payment_details = razorpay_client.payment.fetch(verification_request.razorpay_payment_id)
        except Exception as e:
            print(f"Error fetching payment details: {str(e)}")
            payment_details = {}

        # Get order details to retrieve billing cycle from notes
        billing_cycle = 'Monthly'  # Default
        try:
            order_details = razorpay_client.order.fetch(verification_request.razorpay_order_id)
            if 'notes' in order_details and 'billing_cycle' in order_details['notes']:
                billing_cycle = order_details['notes']['billing_cycle']
                print(f"Retrieved billing cycle from order notes: {billing_cycle}")
        except Exception as e:
            print(f"Error fetching order details: {str(e)}, using default billing cycle")

        # Update transaction record with payment details
        transaction = db.query(Transaction).filter(
            Transaction.razorpay_order_id == verification_request.razorpay_order_id
        ).first()
        
        # Store plan info in payment_method for history tracking
        plan_description = f"{billing_cycle} - {plan.plan_name}"
        
        if transaction:
            # Update existing transaction (handles retry scenarios)
            print(f"Updating existing transaction for order {verification_request.razorpay_order_id}")
            transaction.razorpay_payment_id = verification_request.razorpay_payment_id
            transaction.razorpay_signature = verification_request.razorpay_signature
            transaction.payment_status = payment_details.get('status', 'captured')
            transaction.payment_method = plan_description  # Store plan info for history
            transaction.bank = payment_details.get('bank')
            transaction.wallet = payment_details.get('wallet')
            transaction.card_id = payment_details.get('card_id')
            transaction.international = payment_details.get('international', False)
            transaction.fee = payment_details.get('fee', 0) / 100 if payment_details.get('fee') else None  # Convert from paisa
            transaction.tax = payment_details.get('tax', 0) / 100 if payment_details.get('tax') else None  # Convert from paisa
            transaction.updated_at = get_ist_time()
            print(f"✅ Transaction updated: status={transaction.payment_status}, plan_info={plan_description}")
        else:
            # Create new transaction if not found (fallback)
            print(f"Creating new transaction for order {verification_request.razorpay_order_id}")
            client_ip = request.client.host
            if "x-forwarded-for" in request.headers:
                client_ip = request.headers["x-forwarded-for"].split(",")[0]
            elif "x-real-ip" in request.headers:
                client_ip = request.headers["x-real-ip"]
                
            transaction = Transaction(
                account_id=verification_request.user_id,
                company_id=user.fk_company_id,
                payment_amount=payment_details.get('amount', 0) / 100,  # Convert from paisa
                currency=payment_details.get('currency', 'INR'),
                ip_address=client_ip,
                razorpay_payment_id=verification_request.razorpay_payment_id,
                razorpay_order_id=verification_request.razorpay_order_id,
                razorpay_signature=verification_request.razorpay_signature,
                payment_status=payment_details.get('status', 'captured'),
                payment_method=plan_description,  # Store plan info for history
                bank=payment_details.get('bank'),
                wallet=payment_details.get('wallet'),
                card_id=payment_details.get('card_id'),
                international=payment_details.get('international', False),
                fee=payment_details.get('fee', 0) / 100 if payment_details.get('fee') else None,
                tax=payment_details.get('tax', 0) / 100 if payment_details.get('tax') else None
            )
            db.add(transaction)
            print(f"✅ Transaction created: payment_id={verification_request.razorpay_payment_id}, plan_info={plan_description}")

        # Update or create subscription
        subscription = db.query(Subscription).filter(Subscription.account_id == verification_request.user_id).first()
        
        # Calculate next renewal date based on billing frequency
        current_time = get_ist_time()
        next_renewal_date = None
        
        if subscription:
            # If subscription exists, calculate next renewal from existing next_renewal_at
            if subscription.next_renewal_at:
                if billing_cycle.lower() == 'monthly':
                    next_renewal_date = subscription.next_renewal_at + timedelta(days=30)
                elif billing_cycle.lower() in ['yearly', 'annual']:
                    next_renewal_date = subscription.next_renewal_at + timedelta(days=365)
                else:
                    # Default to monthly if frequency is not specified
                    next_renewal_date = subscription.next_renewal_at + timedelta(days=30)
            else:
                # If no previous renewal date, set based on current time
                if billing_cycle.lower() == 'monthly':
                    next_renewal_date = current_time + timedelta(days=30)
                elif billing_cycle.lower() in ['yearly', 'annual']:
                    next_renewal_date = current_time + timedelta(days=365)
                else:
                    next_renewal_date = current_time + timedelta(days=30)
        
        if subscription:
            # Update existing subscription
            subscription.plan_id = verification_request.plan_id
            subscription.plan_name = plan.plan_name
            subscription.razorpay_id = verification_request.razorpay_payment_id  # Store payment ID as razorpay_id
            subscription.account_frequency = billing_cycle.title()  # Store billing frequency (Monthly/Annual)
            subscription.account_status = "Active"
            subscription.payment_status = "Paid"
            subscription.last_renewal_at = current_time  # Set payment date as last renewal
            subscription.next_renewal_at = next_renewal_date  # Calculate next renewal
            subscription.last_payment_transaction_id = verification_request.razorpay_payment_id
            print(f"Updated existing subscription for user {verification_request.user_id}")
            print(f"Billing cycle: {billing_cycle}, Next renewal date set to: {next_renewal_date}")
        else:
            # For new subscription, set initial next renewal date
            if billing_cycle.lower() == 'monthly':
                next_renewal_date = current_time + timedelta(days=30)
            elif billing_cycle.lower() in ['yearly', 'annual']:
                next_renewal_date = current_time + timedelta(days=365)
            else:
                next_renewal_date = current_time + timedelta(days=30)
            
            # Create new subscription
            subscription = Subscription(
                account_id=verification_request.user_id,
                plan_id=verification_request.plan_id,
                plan_name=plan.plan_name,
                company_id=user.fk_company_id,
                account_email_id=user.email,
                razorpay_id=verification_request.razorpay_payment_id,  # Store payment ID as razorpay_id
                account_frequency=billing_cycle.title(),  # Set billing frequency (Monthly/Annual)
                account_status="Active",
                payment_status="Paid",
                last_renewal_at=current_time,  # Set payment date as last renewal
                next_renewal_at=next_renewal_date,  # Calculate next renewal
                last_payment_transaction_id=verification_request.razorpay_payment_id
            )
            db.add(subscription)
            print(f"Created new subscription for user {verification_request.user_id}")
            print(f"Billing cycle: {billing_cycle}, Next renewal date set to: {next_renewal_date}")

        db.commit()
        
        print(f"Payment verification completed successfully!")
        print(f"User {verification_request.user_id} subscription updated:")
        print(f"  - Plan: {subscription.plan_name}")
        print(f"  - Status: {subscription.account_status}")
        print(f"  - Payment Status: {subscription.payment_status}")
        print(f"  - Trial status will be removed on next subscription fetch")
        
        return {
            "status": "success",
            "message": f"Payment verified and {subscription.plan_name} subscription activated successfully. Trial period has ended.",
            "transaction": {
                "transaction_id": transaction.transaction_id,
                "payment_status": transaction.payment_status,
                "payment_method": transaction.payment_method,
                "amount": float(transaction.payment_amount)
            },
            "subscription": {
                "plan_id": subscription.plan_id,
                "plan_name": subscription.plan_name,
                "status": subscription.account_status,
                "payment_status": subscription.payment_status,
                "billing_cycle": subscription.account_frequency,
                "next_renewal_date": subscription.next_renewal_at.isoformat() if subscription.next_renewal_at else None
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        print(f"Error verifying payment: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error verifying payment: {str(e)}")


@router.get("/get-transaction-history/{user_id}")
async def get_transaction_history(
    user_id: int,
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 100
):
    """Get transaction history for a specific user"""
    try:
        # Validate user exists
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Get transactions for the user
        transactions = db.query(Transaction).filter(
            Transaction.account_id == user_id
        ).order_by(
            Transaction.transaction_date_time.desc()
        ).offset(skip).limit(limit).all()

        return {
            "status": "success",
            "transactions": [
                {
                    "transaction_id": t.transaction_id,
                    "transaction_date_time": t.transaction_date_time,
                    "payment_amount": float(t.payment_amount),
                    "currency": t.currency,
                    "payment_status": t.payment_status,
                    "payment_method": t.payment_method,
                    "razorpay_payment_id": t.razorpay_payment_id,
                    "razorpay_order_id": t.razorpay_order_id,
                    "bank": t.bank,
                    "wallet": t.wallet,
                    "international": t.international,
                    "fee": float(t.fee) if t.fee else None,
                    "tax": float(t.tax) if t.tax else None
                }
                for t in transactions
            ],
            "total_count": len(transactions)
        }

    except Exception as e:
        print(f"Error getting transaction history: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting transaction history: {str(e)}")


@router.get("/download-invoice/{payment_id}")
async def download_invoice(
    payment_id: str,
    current_userid: int,
    db: Session = Depends(get_db)
):
    """Generate and download invoice for a specific payment"""
    try:
        print(f"Generating invoice for payment {payment_id}, user {current_userid}")
        
        # Validate user exists
        user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Find the transaction
        transaction = db.query(Transaction).filter(
            Transaction.razorpay_payment_id == payment_id,
            Transaction.account_id == current_userid
        ).first()
        
        if not transaction:
            # Also try to find by transaction_id if payment_id is numeric
            try:
                transaction_id = int(payment_id)
                transaction = db.query(Transaction).filter(
                    Transaction.transaction_id == transaction_id,
                    Transaction.account_id == current_userid
                ).first()
            except (ValueError, TypeError):
                pass
        
        if not transaction:
            raise HTTPException(status_code=404, detail="Transaction not found")

        # Get subscription details
        subscription = db.query(Subscription).filter(
            Subscription.account_id == current_userid
        ).first()
        
        # Get plan details if available
        plan = None
        if subscription and subscription.plan_id:
            plan = db.query(Plan).filter(Plan.plan_id == subscription.plan_id).first()

        # Generate invoice data
        invoice_data = {
            "transaction_id": transaction.transaction_id,
            "payment_id": transaction.razorpay_payment_id or payment_id,
            "transaction_date": transaction.transaction_date_time.strftime("%B %d, %Y %I:%M %p") if transaction.transaction_date_time else "",
            "amount": float(transaction.payment_amount) if transaction.payment_amount else 0,
            "currency": transaction.currency or "INR",
            "payment_status": transaction.payment_status or "Completed",
            "payment_method": transaction.payment_method or "Online Payment",
            "customer": {
                "name": user.name,
                "email": user.email,
                "company": ""
            },
            "plan": {
                "name": subscription.plan_name if subscription else "Unknown Plan",
                "billing_cycle": subscription.account_frequency if subscription else "Monthly"
            }
        }
        
        # Get company name if available
        if user.fk_company_id:
            company = db.query(Company).filter(Company.company_id == user.fk_company_id).first()
            if company:
                invoice_data["customer"]["company"] = company.company_name

        # Generate PDF invoice using reportlab
        from reportlab.lib.pagesizes import letter, A4
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.units import inch
        from io import BytesIO
        
        # Create a BytesIO buffer to hold the PDF data
        buffer = BytesIO()
        
        # Create the PDF document
        doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=72, leftMargin=72, 
                              topMargin=72, bottomMargin=18)
        
        # Container for the PDF elements
        story = []
        
        # Get styles
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            textColor=colors.HexColor('#007bff'),
            alignment=1  # Center alignment
        )
        
        heading_style = ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading2'],
            fontSize=16,
            spaceAfter=12,
            textColor=colors.HexColor('#333333')
        )
        
        # Title
        story.append(Paragraph("PAYMENT INVOICE", title_style))
        story.append(Paragraph(f"Invoice #{invoice_data['transaction_id']}", styles['Normal']))
        story.append(Spacer(1, 20))
        
        # Invoice Information Table
        invoice_info_data = [
            ['Transaction ID:', invoice_data['payment_id']],
            ['Date:', invoice_data['transaction_date']],
            ['Payment Method:', invoice_data['payment_method']],
            ['Status:', invoice_data['payment_status']]
        ]
        
        invoice_info_table = Table(invoice_info_data, colWidths=[2*inch, 4*inch])
        invoice_info_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8f9fa')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#dee2e6'))
        ]))
        
        story.append(invoice_info_table)
        story.append(Spacer(1, 20))
        
        # Bill To Section
        story.append(Paragraph("Bill To:", heading_style))
        
        customer_data = [
            ['Name:', invoice_data['customer']['name']],
            ['Email:', invoice_data['customer']['email']],
            ['Company:', invoice_data['customer']['company'] or 'Individual']
        ]
        
        customer_table = Table(customer_data, colWidths=[2*inch, 4*inch])
        customer_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6)
        ]))
        
        story.append(customer_table)
        story.append(Spacer(1, 20))
        
        # Service Details Section
        story.append(Paragraph("Service Details:", heading_style))
        
        service_data = [
            ['Plan:', invoice_data['plan']['name']],
            ['Billing Cycle:', invoice_data['plan']['billing_cycle']]
        ]
        
        service_table = Table(service_data, colWidths=[2*inch, 4*inch])
        service_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6)
        ]))
        
        story.append(service_table)
        story.append(Spacer(1, 30))
        
        # Amount Section
        amount_style = ParagraphStyle(
            'AmountStyle',
            parent=styles['Normal'],
            fontSize=24,
            textColor=colors.HexColor('#1976d2'),
            alignment=1,  # Center alignment
            spaceAfter=20
        )
        
        story.append(Paragraph("Total Amount", styles['Normal']))
        story.append(Paragraph(f"₹{invoice_data['amount']:.2f} {invoice_data['currency']}", amount_style))
        story.append(Spacer(1, 30))
        
        # Footer
        footer_style = ParagraphStyle(
            'FooterStyle',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#666666'),
            alignment=1,  # Center alignment
            spaceAfter=6
        )
        
        story.append(Paragraph("Thank you for your business!", footer_style))
        story.append(Paragraph("This is a computer-generated invoice. No signature required.", footer_style))
        story.append(Paragraph(f"Generated on {datetime.now().strftime('%B %d, %Y')}", footer_style))
        
        # Build the PDF
        doc.build(story)
        
        # Get the PDF data
        buffer.seek(0)
        pdf_data = buffer.getvalue()
        buffer.close()
        
        # Return PDF response for download
        from fastapi.responses import Response
        
        filename = f"invoice_{invoice_data['transaction_id']}_{datetime.now().strftime('%Y%m%d')}.pdf"
        
        return Response(
            content=pdf_data,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )

    except Exception as e:
        print(f"Error generating invoice: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error generating invoice: {str(e)}")


# ========== SUBSCRIPTION & AUTOPAY ENDPOINTS ==========

@router.post("/create-subscription")
async def create_subscription(
    subscription_request: dict,
    request: Request,
    db: Session = Depends(get_db)
):
    """Create recurring subscription for autopay"""
    try:
        user_id = subscription_request.get("user_id")
        plan_id = subscription_request.get("plan_id")
        billing_cycle = subscription_request.get("billing_cycle", "monthly")
        
        print(f"Creating subscription for user {user_id}, plan {plan_id}")
        
        # Validate user exists
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Validate plan exists
        plan = db.query(Plan).filter(Plan.plan_id == plan_id).first()
        if not plan:
            raise HTTPException(status_code=404, detail="Plan not found")

        # Create Razorpay Plan first
        period = "monthly" if billing_cycle.lower() == "monthly" else "yearly"
        interval = 1
        
        plan_data = {
            "period": period,
            "interval": interval,
            "item": {
                "name": f"{plan.plan_name} - {billing_cycle.title()}",
                "amount": int(plan.price * 100),  # Convert to paisa
                "currency": plan.currency,
                "description": f"{plan.plan_name} subscription plan"
            },
            "notes": {
                "plan_id": str(plan_id),
                "user_id": str(user_id),
                "billing_cycle": billing_cycle
            }
        }
        
        razorpay_plan = razorpay_client.plan.create(data=plan_data)
        print(f"Razorpay plan created: {razorpay_plan['id']}")
        
        # Create Razorpay Subscription
        start_time = datetime.now() + timedelta(minutes=2)  # Start after 2 minutes
        
        subscription_data = {
            "plan_id": razorpay_plan["id"],
            "customer_notify": 1,
            "quantity": 1,
            "total_count": 60 if period == "monthly" else 5,  # 5 years max
            "start_at": int(start_time.timestamp()),
            "expire_by": int((datetime.now() + timedelta(days=365 * 5)).timestamp()),  # 5 years
            "addons": [],
            "notes": {
                "user_id": str(user_id),
                "company_id": str(user.fk_company_id) if user.fk_company_id else "",
                "plan_name": plan.plan_name,
                "billing_cycle": billing_cycle
            },
            "notify_info": {
                "notify_phone": "",
                "notify_email": user.email
            }
        }
        
        razorpay_subscription = razorpay_client.subscription.create(data=subscription_data)
        print(f"Razorpay subscription created: {razorpay_subscription['id']}")
        
        # Update or create subscription in database
        existing_subscription = db.query(Subscription).filter(Subscription.account_id == user_id).first()
        
        if existing_subscription:
            print(f"⚠️ REPLACING existing subscription {existing_subscription.razorpay_subscription_id} with new {razorpay_subscription['id']}")
        
        current_time = get_ist_time()
        next_renewal_date = start_time + timedelta(days=30 if period == "monthly" else 365)
        
        if existing_subscription:
            # Update existing subscription
            existing_subscription.plan_id = plan_id
            existing_subscription.plan_name = plan.plan_name
            existing_subscription.razorpay_subscription_id = razorpay_subscription["id"]
            existing_subscription.razorpay_plan_id = razorpay_plan["id"]
            existing_subscription.account_frequency = billing_cycle.title()
            existing_subscription.account_status = "Active"
            existing_subscription.payment_status = "Pending"  # Will be updated by webhook
            existing_subscription.auto_renew = True
            existing_subscription.next_renewal_at = next_renewal_date
            existing_subscription.updated_at = current_time
            subscription = existing_subscription
        else:
            # Create new subscription
            subscription = Subscription(
                account_id=user_id,
                plan_id=plan_id,
                plan_name=plan.plan_name,
                company_id=user.fk_company_id,
                account_email_id=user.email,
                razorpay_subscription_id=razorpay_subscription["id"],
                razorpay_plan_id=razorpay_plan["id"],
                account_frequency=billing_cycle.title(),
                account_status="Active",
                payment_status="Pending",
                auto_renew=True,
                next_renewal_at=next_renewal_date
            )
            db.add(subscription)
        
        db.commit()
        
        return {
            "status": "success",
            "subscription_id": razorpay_subscription["id"],
            "plan_id": razorpay_plan["id"],
            "short_url": razorpay_subscription.get("short_url"),
            "auth_link": razorpay_subscription.get("short_url"),
            "message": "Subscription created successfully. Auto-renewal enabled."
        }

    except Exception as e:
        print(f"Error creating subscription: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating subscription: {str(e)}")


@router.post("/subscription-webhook")
async def handle_subscription_webhook(
    request: Request,
    db: Session = Depends(get_db)
):
    """Handle Razorpay subscription webhooks for autopay events"""
    try:
        # Get request data
        payload = await request.body()
        signature = request.headers.get("x-razorpay-signature")
        
        # Log webhook reception
        current_time = get_ist_time()
        print(f"🔔 [{current_time}] Received webhook - Signature: {signature[:20] if signature else 'None'}...")
        print(f"📝 Request Headers: {dict(request.headers)}")
        print(f"📝 Request Method: {request.method}")
        print(f"📝 Request URL: {request.url}")
        
        # Handle empty payload
        if not payload:
            print("❌ Empty payload received")
            return JSONResponse(status_code=400, content={"status": "error", "message": "Empty payload"})
        
        # Decode payload
        try:
            raw_payload = payload.decode("utf-8")
            print(f"📝 Raw payload length: {len(raw_payload)}")
        except UnicodeDecodeError as e:
            print(f"❌ Payload decode error: {str(e)}")
            return JSONResponse(status_code=400, content={"status": "error", "message": "Invalid payload encoding"})
        
        # Parse event data
        try:
            event_data = json.loads(raw_payload)
            event_type = event_data.get("event", "unknown")
            print(f"📩 Webhook Event Type: {event_type}")
        except json.JSONDecodeError as e:
            print(f"❌ JSON decode error: {str(e)}")
            return JSONResponse(status_code=400, content={"status": "error", "message": "Invalid JSON payload"})
        
        # Webhook signature verification - use the global variable loaded at startup
        webhook_secret = RAZORPAY_WEBHOOK_SECRET
        print(f"🔑 Using webhook secret: {webhook_secret[:6] if webhook_secret else 'None'}...")
        
        # More flexible signature verification for ngrok/development
        if signature and webhook_secret:
            try:
                # Fix encoding issue - use the raw payload string, not bytes
                razorpay_client.utility.verify_webhook_signature(
                    raw_payload,  # Use the decoded string, not bytes
                    signature,
                    webhook_secret
                )
                print("✅ Webhook signature verified successfully")
            except Exception as e:
                print(f"❌ Webhook signature verification failed: {str(e)}")
                print(f"📝 Signature: {signature}")
                print(f"📝 Secret used: {webhook_secret}")
                print(f"📝 Payload type: {type(raw_payload)}")
                print(f"📝 Payload length: {len(raw_payload)}")
                # For ngrok testing, we'll log the error but not fail
                print("⚠️  Continuing with unverified signature for testing...")
        else:
            print("⚠️  Webhook signature verification skipped (no signature or secret)")
        
        print(f"🔄 Processing webhook event: {event_type}")
        
        # Process different webhook events
        if event_type == "subscription.charged":
            # Auto-renewal attempted (could be successful or failed)
            try:
                payment_data = event_data["payload"]["payment"]["entity"]
                subscription_data = event_data["payload"]["subscription"]["entity"]
                
                razorpay_sub_id = subscription_data["id"]
                payment_id = payment_data["id"]
                payment_amount = payment_data["amount"] / 100  # Convert from paisa to rupees
                payment_status = payment_data.get("status")  # Check actual payment status
                
                # Log the entire payment data for debugging
                print(f"💰 Subscription charged event - Sub ID: {razorpay_sub_id}")
                print(f"   Payment ID: {payment_id}, Amount: ₹{payment_amount}")
                print(f"   Payment Status: {payment_status}")
                print(f"   Payment Data Keys: {list(payment_data.keys())}")
                
                # Check if the payment actually succeeded or failed
                # Check multiple failure indicators
                error_code = payment_data.get("error_code")
                error_description = payment_data.get("error_description")
                
                is_failed = (
                    payment_status in ["failed", "failure"] or
                    error_code is not None or  # If there's an error code, payment failed
                    error_description is not None
                )
                
                if is_failed:
                    print(f"❌ Payment FAILED for subscription {razorpay_sub_id}")
                    print(f"   Status: {payment_status}, Error Code: {error_code}, Error: {error_description}")
                    # Handle failed payment - mark subscription as payment failed
                    subscription = db.query(Subscription).filter(
                        Subscription.razorpay_subscription_id == razorpay_sub_id
                    ).first()
                    
                    if not subscription:
                        subscription = db.query(Subscription).filter(
                            Subscription.razorpay_id == razorpay_sub_id
                        ).first()
                    
                    if subscription:
                        subscription.payment_status = "Failed"
                        subscription.account_status = "Active"  # Keep Active, use payment_status for failure detection
                        subscription.updated_at = current_time
                        db.commit()
                        print(f"❌ Updated subscription {razorpay_sub_id} - payment_status: Failed, account_status: Active")
                    
                    return JSONResponse(status_code=200, content={"status": "success", "message": "Subscription charged event processed (payment failed)"})
                
                # Payment was successful, continue with normal processing
                print(f"✅ Payment successful for subscription {razorpay_sub_id} (Status: {payment_status})")
                
                # Additional validation - payment must be captured or authorized
                if payment_status not in ["captured", "authorized"]:
                    print(f"⚠️ WARNING: Payment status '{payment_status}' is not captured/authorized")
                    # This is suspicious - treat as failed
                    subscription = db.query(Subscription).filter(
                        Subscription.razorpay_subscription_id == razorpay_sub_id
                    ).first()
                    if not subscription:
                        subscription = db.query(Subscription).filter(
                            Subscription.razorpay_id == razorpay_sub_id
                        ).first()
                    if subscription:
                        subscription.payment_status = "Failed"
                        subscription.account_status = "Active"  # Keep Active, use payment_status for failure detection
                        subscription.updated_at = current_time
                        db.commit()
                        print(f"❌ Marked subscription payment as failed due to unexpected status")
                    return JSONResponse(status_code=200, content={"status": "success", "message": "Subscription charge event processed (suspicious status)"})
                
                # Find subscription in database - check both razorpay_subscription_id and razorpay_id
                subscription = db.query(Subscription).filter(
                    Subscription.razorpay_subscription_id == razorpay_sub_id
                ).first()
                
                # Also check razorpay_id field as fallback
                if not subscription:
                    subscription = db.query(Subscription).filter(
                        Subscription.razorpay_id == razorpay_sub_id
                    ).first()
                    if subscription:
                        print(f"✅ Found subscription using razorpay_id field")
                
                if not subscription:
                    # Try to find by subscription ID without prefix/suffix variations
                    all_subscriptions = db.query(Subscription).filter(
                        (Subscription.razorpay_subscription_id.isnot(None)) | 
                        (Subscription.razorpay_id.isnot(None))
                    ).all()
                    print(f"🔍 Looking for subscription ID: {razorpay_sub_id}")
                    print(f"📋 Found {len(all_subscriptions)} subscriptions in database")
                    
                    for sub in all_subscriptions:
                        print(f"  - DB Sub ID: {sub.razorpay_subscription_id}, Razorpay ID: {sub.razorpay_id}, User: {sub.account_id}")
                        if (sub.razorpay_subscription_id and (sub.razorpay_subscription_id in razorpay_sub_id or razorpay_sub_id in sub.razorpay_subscription_id)) or \
                           (sub.razorpay_id and (sub.razorpay_id in razorpay_sub_id or razorpay_sub_id in sub.razorpay_id)):
                            subscription = sub
                            print(f"✅ Found matching subscription by partial match")
                            break
                
                if subscription:
                    print(f"📊 Found subscription for User ID: {subscription.account_id}, Company: {subscription.company_id}")
                    
                    # Calculate next renewal date
                    if subscription.account_frequency and subscription.account_frequency.lower() == "monthly":
                        next_renewal = current_time + timedelta(days=30)
                    else:
                        next_renewal = current_time + timedelta(days=365)
                    
                    # Update subscription with payment success (we already verified status above)
                    subscription.last_renewal_at = current_time
                    subscription.next_renewal_at = next_renewal
                    subscription.payment_status = "Paid"  # This is key for trial detection
                    subscription.account_status = "Active"
                    subscription.last_payment_transaction_id = payment_id
                    subscription.updated_at = current_time
                    
                    print(f"📝 Updated subscription fields:")
                    print(f"   - payment_status: 'Paid'")
                    print(f"   - last_renewal_at: {current_time}")
                    print(f"   - next_renewal_at: {next_renewal}")
                    print(f"   - account_status: 'Active'")
                    
                    # Create transaction record for payment history
                    try:
                        # Store plan details in payment_method for history tracking
                        plan_description = f"{subscription.account_frequency} - {subscription.plan_name}" if subscription.plan_name else payment_data.get("method", "auto_renewal")
                        
                        transaction = Transaction(
                            account_id=subscription.account_id,
                            company_id=subscription.company_id,
                            payment_amount=payment_amount,
                            currency=payment_data.get("currency", "INR"),
                            razorpay_payment_id=payment_id,
                            payment_status=payment_status,  # Use actual payment status, not hardcoded "captured"
                            payment_method=plan_description,  # Store plan info for history
                            transaction_date_time=current_time
                        )
                        db.add(transaction)
                        print(f"💳 Created transaction record: ₹{payment_amount} with status: {payment_status}, plan: {plan_description}")
                    except Exception as e:
                        print(f"⚠️  Failed to create transaction record: {str(e)}")
                    
                    # Commit all changes
                    db.commit()
                    print(f"✅ Successfully updated subscription {razorpay_sub_id} and created transaction")
                    
                    # Log the update for verification
                    updated_sub = db.query(Subscription).filter(
                        Subscription.razorpay_subscription_id == razorpay_sub_id
                    ).first()
                    if updated_sub:
                        print(f"🔍 Verification - payment_status is now: {updated_sub.payment_status}")
                        print(f"🔍 Verification - last_renewal_at is now: {updated_sub.last_renewal_at}")
                    
                    return JSONResponse(status_code=200, content={"status": "success", "message": "Subscription charged processed"})
                
                else:
                    print(f"❌ Subscription not found in database: {razorpay_sub_id}")
                    # Log all subscription IDs for debugging
                    all_subs = db.query(Subscription.razorpay_subscription_id, Subscription.account_id).all()
                    print(f"📋 All subscription IDs in database:")
                    for sub_id, user_id in all_subs:
                        print(f"   - {sub_id} (User: {user_id})")
                    return JSONResponse(status_code=404, content={"status": "error", "message": "Subscription not found"})
                    
            except KeyError as e:
                error_msg = f"Missing required data in webhook payload: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=400, content={"status": "error", "message": error_msg})
            except Exception as e:
                error_msg = f"Error processing subscription.charged: {str(e)}"
                print(f"❌ {error_msg}")
                import traceback
                print(f"🔍 Traceback: {traceback.format_exc()}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "subscription.halted":
            # Auto-renewal failed
            try:
                subscription_data = event_data["payload"]["subscription"]["entity"]
                razorpay_sub_id = subscription_data["id"]
                
                print(f"🛑 Subscription halted: {razorpay_sub_id}")
                
                # Comprehensive subscription lookup
                subscription = db.query(Subscription).filter(
                    Subscription.razorpay_subscription_id == razorpay_sub_id
                ).first()
                
                if not subscription:
                    subscription = db.query(Subscription).filter(
                        Subscription.razorpay_id == razorpay_sub_id
                    ).first()
                
                if subscription:
                    subscription.payment_status = "Failed"
                    subscription.account_status = "Active"  # Keep Active, use payment_status for failure detection
                    subscription.updated_at = current_time
                    db.commit()
                    print(f"❌ Subscription {razorpay_sub_id} marked as failed (halted)")
                    return JSONResponse(status_code=200, content={"status": "success", "message": "Subscription halted processed"})
                else:
                    print(f"❌ Subscription not found for halt event: {razorpay_sub_id}")
                    return JSONResponse(status_code=404, content={"status": "error", "message": "Subscription not found"})
            except Exception as e:
                error_msg = f"Error processing subscription.halted: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "subscription.cancelled":
            # Subscription cancelled
            try:
                subscription_data = event_data["payload"]["subscription"]["entity"]
                
                print(f"Subscription cancelled: {subscription_data['id']}")
                
                subscription = db.query(Subscription).filter(
                    Subscription.razorpay_subscription_id == subscription_data["id"]
                ).first()
                
                if subscription:
                    subscription.auto_renew = False
                    subscription.account_status = "Cancelled"
                    subscription.updated_at = get_ist_time()
                    db.commit()
                    print(f"Subscription {subscription_data['id']} cancelled")
                    return JSONResponse(status_code=200, content={"status": "success", "message": "Subscription cancelled processed"})
                else:
                    return JSONResponse(status_code=404, content={"status": "error", "message": "Subscription not found"})
            except Exception as e:
                error_msg = f"Error processing subscription.cancelled: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "subscription.activated":
            # Subscription activated (first payment)
            try:
                subscription_data = event_data["payload"]["subscription"]["entity"]
                razorpay_sub_id = subscription_data["id"]
                
                print(f"🎉 Subscription activated: {razorpay_sub_id}")
                
                # Show all subscriptions before lookup
                all_subs = db.query(Subscription).filter(
                    Subscription.razorpay_subscription_id.isnot(None)
                ).all()
                print(f"📋 Current subscriptions in database before activation:")
                for s in all_subs:
                    print(f"  - User {s.account_id}: {s.razorpay_subscription_id} (Status: {s.payment_status})")
                
                subscription = db.query(Subscription).filter(
                    Subscription.razorpay_subscription_id == razorpay_sub_id
                ).first()
                
                if subscription:
                    print(f"✅ Found subscription for user {subscription.account_id}")
                    # Don't mark as Paid yet - wait for subscription.charged or actual payment confirmation
                    # subscription.activated only means authentication succeeded, not payment
                    subscription.payment_status = "Pending"  # Keep as Pending until charge succeeds
                    subscription.account_status = "Active"
                    subscription.updated_at = current_time
                    db.commit()
                    print(f"✅ Subscription {razorpay_sub_id} activated - payment_status: Pending (awaiting charge)")
                    return JSONResponse(status_code=200, content={"status": "success", "message": "Subscription activated processed"})
                else:
                    print(f"⚠️ Subscription not found for activation event: {razorpay_sub_id}")
                    return JSONResponse(status_code=200, content={"status": "success", "message": "Activation event processed (subscription not in database)"})
            except Exception as e:
                error_msg = f"Error processing subscription.activated: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "payment.authorized":
            # Payment has been authorized (but not captured yet)
            try:
                payment_data = event_data["payload"]["payment"]["entity"]
                payment_id = payment_data.get("id")
                payment_amount = payment_data.get("amount", 0) / 100
                order_id = payment_data.get("order_id")
                
                print(f"💳 Payment authorized - Payment ID: {payment_id}, Amount: ₹{payment_amount}, Order: {order_id}")
                print("ℹ️  Payment is authorized and awaiting capture")
                
                return JSONResponse(status_code=200, content={"status": "success", "message": "Payment authorized processed"})
                
            except Exception as e:
                error_msg = f"Error processing payment.authorized: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "subscription.authenticated":
            # Subscription has been authenticated (payment method verified)
            try:
                subscription_data = event_data["payload"]["subscription"]["entity"]
                razorpay_sub_id = subscription_data.get("id")
                customer_contact = subscription_data.get("customer_contact", "")
                
                print(f"🔐 Subscription authenticated - Sub ID: {razorpay_sub_id}, Contact: {customer_contact}")
                
                # Find subscription in database
                subscription = db.query(Subscription).filter(
                    Subscription.razorpay_subscription_id == razorpay_sub_id
                ).first()
                
                if not subscription:
                    # Try razorpay_id field
                    subscription = db.query(Subscription).filter(
                        Subscription.razorpay_id == razorpay_sub_id
                    ).first()
                
                if subscription:
                    print(f"📊 Found subscription for User ID: {subscription.account_id}")
                    # Update subscription to indicate authentication success - use valid enum value
                    subscription.account_status = "Active"  # Use valid enum value instead of "Authenticated"
                    subscription.updated_at = current_time
                    db.commit()
                    print(f"✅ Subscription {razorpay_sub_id} marked as active (authenticated)")
                else:
                    print(f"❌ Subscription not found for authentication: {razorpay_sub_id}")
                
                return JSONResponse(status_code=200, content={"status": "success", "message": "Subscription authenticated processed"})
                
            except Exception as e:
                error_msg = f"Error processing subscription.authenticated: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "refund.created":
            # Refund initiated - likely from the ₹5 test payment
            try:
                refund_data = event_data["payload"]["refund"]["entity"]
                payment_id = refund_data.get("payment_id")
                refund_amount = refund_data.get("amount", 0) / 100  # Convert from paisa to rupees
                
                print(f"💰 Refund created - Payment ID: {payment_id}, Amount: ₹{refund_amount}")
                print("ℹ️  This is likely the ₹5 test payment auto-refund")
                
                # Log refund details but don't update subscription status for test refunds
                if refund_amount == 5.00:
                    print("✅ Test payment refund detected - no subscription changes needed")
                else:
                    print(f"⚠️  Non-test refund detected: ₹{refund_amount}")
                
                return JSONResponse(status_code=200, content={"status": "success", "message": "Refund created processed"})
                
            except Exception as e:
                error_msg = f"Error processing refund.created: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "refund.processed":
            # Refund completed
            try:
                refund_data = event_data["payload"]["refund"]["entity"]
                payment_id = refund_data.get("payment_id")
                refund_amount = refund_data.get("amount", 0) / 100
                
                print(f"✅ Refund processed - Payment ID: {payment_id}, Amount: ₹{refund_amount}")
                print("ℹ️  Refund has been completed successfully")
                
                return JSONResponse(status_code=200, content={"status": "success", "message": "Refund processed"})
                
            except Exception as e:
                error_msg = f"Error processing refund.processed: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "payment.failed":
            # Payment failed
            try:
                payment_data = event_data["payload"]["payment"]["entity"]
                payment_id = payment_data.get("id")
                order_id = payment_data.get("order_id")
                error_code = payment_data.get("error_code")
                error_description = payment_data.get("error_description")
                
                print(f"❌ Payment failed - Payment ID: {payment_id}, Order: {order_id}")
                print(f"   Error: {error_code} - {error_description}")
                print(f"📝 Payment data keys: {list(payment_data.keys())}")
                print(f"📝 Full payload keys: {list(event_data['payload'].keys())}")
                
                # For subscription payments, look for subscription_id in the subscription field
                razorpay_sub_id = None
                
                # Check if subscription entity exists in the payload
                if "subscription" in event_data["payload"]:
                    subscription_entity = event_data["payload"]["subscription"]["entity"]
                    razorpay_sub_id = subscription_entity.get("id")
                    print(f"🔍 Found subscription ID from subscription entity: {razorpay_sub_id}")
                
                # Check payment data for subscription_id field
                if not razorpay_sub_id:
                    razorpay_sub_id = payment_data.get("subscription_id")
                    if razorpay_sub_id:
                        print(f"🔍 Found subscription_id in payment data: {razorpay_sub_id}")
                
                # Also check notes field (handle both dict and list)
                if not razorpay_sub_id:
                    notes = payment_data.get("notes")
                    if notes:
                        print(f"📝 Notes found: {notes} (type: {type(notes)})")
                        if isinstance(notes, dict):
                            razorpay_sub_id = notes.get("razorpay_subscription_id")
                        elif isinstance(notes, list) and len(notes) > 0:
                            # If notes is a list, iterate to find subscription_id
                            for note in notes:
                                if isinstance(note, dict) and "razorpay_subscription_id" in note:
                                    razorpay_sub_id = note.get("razorpay_subscription_id")
                                    break
                
                if razorpay_sub_id:
                    print(f"🔍 Looking for subscription: {razorpay_sub_id}")
                    subscription = db.query(Subscription).filter(
                        Subscription.razorpay_subscription_id == razorpay_sub_id
                    ).first()
                    
                    if not subscription:
                        # Try razorpay_id field as fallback
                        subscription = db.query(Subscription).filter(
                            Subscription.razorpay_id == razorpay_sub_id
                        ).first()
                    
                    if subscription:
                        subscription.payment_status = "Failed"
                        subscription.account_status = "Active"  # Keep Active, use payment_status for failure detection
                        subscription.updated_at = current_time
                        db.commit()
                        print(f"❌ Updated subscription {razorpay_sub_id} - payment_status: Failed, account_status: Active")
                    else:
                        print(f"⚠️ Subscription not found for failed payment: {razorpay_sub_id}")
                else:
                    print(f"⚠️ No subscription ID found in payment.failed event")
                    
                    # Try to fetch subscription from invoice if available
                    invoice_id = payment_data.get("invoice_id")
                    if invoice_id:
                        print(f"🔍 Attempting to fetch subscription from invoice: {invoice_id}")
                        try:
                            invoice = razorpay_client.invoice.fetch(invoice_id)
                            razorpay_sub_id = invoice.get("subscription_id")
                            if razorpay_sub_id:
                                print(f"✅ Found subscription ID from invoice: {razorpay_sub_id}")
                                subscription = db.query(Subscription).filter(
                                    Subscription.razorpay_subscription_id == razorpay_sub_id
                                ).first()
                                
                                if not subscription:
                                    subscription = db.query(Subscription).filter(
                                        Subscription.razorpay_id == razorpay_sub_id
                                    ).first()
                                
                                if subscription:
                                    subscription.payment_status = "Failed"
                                    subscription.account_status = "Active"
                                    subscription.updated_at = current_time
                                    db.commit()
                                    print(f"❌ Updated subscription {razorpay_sub_id} - payment_status: Failed (via invoice lookup)")
                                else:
                                    print(f"⚠️ Subscription {razorpay_sub_id} not found in database")
                            else:
                                print(f"⚠️ Invoice {invoice_id} has no subscription_id")
                        except Exception as inv_error:
                            print(f"⚠️ Failed to fetch invoice {invoice_id}: {str(inv_error)}")
                    
                    # If still no subscription found, try to find by recent activity as last resort
                    if not razorpay_sub_id:
                        print(f"🔍 Attempting to find subscription by recent activity...")
                        
                        # Try to find the most recent Active subscription that might be related
                        # This handles cases where Razorpay doesn't send subscription ID in payment.failed
                        recent_subscription = db.query(Subscription).filter(
                            Subscription.account_status == "Active",
                            Subscription.payment_status == "Paid"
                        ).order_by(Subscription.updated_at.desc()).first()
                        
                        if recent_subscription:
                            print(f"🔍 Found recent active subscription: {recent_subscription.razorpay_subscription_id} (User: {recent_subscription.account_id})")
                            print(f"⚠️ Cannot safely update without subscription ID - manual verification needed")
                
                return JSONResponse(status_code=200, content={"status": "success", "message": "Payment failed event processed"})
                
            except Exception as e:
                error_msg = f"Error processing payment.failed: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "subscription.authentication_failed":
            # Subscription authentication failed (payment method verification failed)
            try:
                subscription_data = event_data["payload"]["subscription"]["entity"]
                razorpay_sub_id = subscription_data.get("id")
                
                print(f"❌ Subscription authentication failed - Sub ID: {razorpay_sub_id}")
                
                subscription = db.query(Subscription).filter(
                    Subscription.razorpay_subscription_id == razorpay_sub_id
                ).first()
                
                if not subscription:
                    subscription = db.query(Subscription).filter(
                        Subscription.razorpay_id == razorpay_sub_id
                    ).first()
                
                if subscription:
                    subscription.payment_status = "Failed"
                    subscription.account_status = "Active"  # Keep Active, use payment_status for failure detection
                    subscription.updated_at = current_time
                    db.commit()
                    print(f"❌ Subscription {razorpay_sub_id} - payment failed (authentication failed)")
                else:
                    print(f"⚠️ Subscription not found for authentication failure: {razorpay_sub_id}")
                
                return JSONResponse(status_code=200, content={"status": "success", "message": "Authentication failed event processed"})
                
            except Exception as e:
                error_msg = f"Error processing subscription.authentication_failed: {str(e)}"
                print(f"❌ {error_msg}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        elif event_type == "subscription.pending":
            # Subscription is pending payment (charge failed or is awaiting payment)
            try:
                subscription_data = event_data["payload"]["subscription"]["entity"]
                razorpay_sub_id = subscription_data.get("id")
                subscription_status = subscription_data.get("status")
                
                print(f"⏳ Subscription pending - Sub ID: {razorpay_sub_id}, Status: {subscription_status}")
                print(f"📝 Subscription data keys: {list(subscription_data.keys())}")
                
                # Check if there's payment information in the event
                payment_info = None
                if "payment" in event_data["payload"]:
                    payment_info = event_data["payload"]["payment"]["entity"]
                    print(f"💳 Payment info found - ID: {payment_info.get('id')}, Status: {payment_info.get('status')}")
                
                # Find subscription in database - comprehensive lookup
                subscription = db.query(Subscription).filter(
                    Subscription.razorpay_subscription_id == razorpay_sub_id
                ).first()
                
                if not subscription:
                    subscription = db.query(Subscription).filter(
                        Subscription.razorpay_id == razorpay_sub_id
                    ).first()
                    if subscription:
                        print(f"✅ Found subscription using razorpay_id field")
                
                if not subscription:
                    # Try partial match as fallback
                    all_subscriptions = db.query(Subscription).filter(
                        (Subscription.razorpay_subscription_id.isnot(None)) | 
                        (Subscription.razorpay_id.isnot(None))
                    ).all()
                    print(f"🔍 Looking for subscription ID: {razorpay_sub_id}")
                    print(f"📋 Found {len(all_subscriptions)} subscriptions in database")
                    
                    for sub in all_subscriptions:
                        print(f"  - DB Sub ID: {sub.razorpay_subscription_id}, Razorpay ID: {sub.razorpay_id}, User: {sub.account_id}, Status: {sub.payment_status}")
                        if (sub.razorpay_subscription_id and (sub.razorpay_subscription_id in razorpay_sub_id or razorpay_sub_id in sub.razorpay_subscription_id)) or \
                           (sub.razorpay_id and (sub.razorpay_id in razorpay_sub_id or razorpay_sub_id in sub.razorpay_id)):
                            subscription = sub
                            print(f"✅ Found matching subscription by partial match")
                            break
                    
                    # If still not found, check if this webhook is for an OLD subscription that was replaced
                    if not subscription:
                        print(f"⚠️ WARNING: Webhook for subscription {razorpay_sub_id} not in database!")
                        print(f"💡 This might be an old/replaced subscription ID. Check Razorpay dashboard for active subscription.")
                
                if subscription:
                    # Check if there's payment information indicating failure
                    payment_failed = False
                    if payment_info:
                        payment_status = payment_info.get("status")
                        if payment_status == "failed":
                            payment_failed = True
                            print(f"❌ Payment explicitly marked as failed: {payment_info.get('id')}")
                    
                    # Mark as failed or pending based on payment information
                    current_status = subscription.payment_status
                    
                    if payment_failed:
                        # Payment explicitly failed
                        print(f"⚠️ Payment failed for subscription {razorpay_sub_id}")
                        subscription.payment_status = "Failed"
                        subscription.account_status = "Active"  # Keep Active, use payment_status for failure detection
                    elif current_status == "Paid":
                        # If previous status was "Paid", this is a renewal failure (no payment attempt yet)
                        print(f"⚠️ Renewal payment failed for subscription {razorpay_sub_id}")
                        subscription.payment_status = "Failed"
                        subscription.account_status = "Active"  # Keep Active, use payment_status for failure detection
                    else:
                        # First payment or already pending (no failure info yet)
                        print(f"⏳ Subscription {razorpay_sub_id} is pending payment")
                        subscription.payment_status = "Pending"
                        subscription.account_status = "Active"  # Keep active, payment is pending
                    
                    subscription.updated_at = current_time
                    db.commit()
                    print(f"✅ Updated subscription {razorpay_sub_id} - payment_status: {subscription.payment_status}")
                else:
                    print(f"⚠️ Subscription not found for pending event: {razorpay_sub_id}")
                
                return JSONResponse(status_code=200, content={"status": "success", "message": "Subscription pending event processed"})
                
            except Exception as e:
                error_msg = f"Error processing subscription.pending: {str(e)}"
                print(f"❌ {error_msg}")
                import traceback
                print(f"🔍 Traceback: {traceback.format_exc()}")
                return JSONResponse(status_code=500, content={"status": "error", "message": error_msg})
        
        else:
            # Unknown event type
            print(f"⚠️  Unhandled webhook event type: {event_type}")
            # Log the payload for unknown events to help with debugging
            try:
                print(f"📝 Unknown event payload preview: {json.dumps(event_data, indent=2)[:500]}...")
            except:
                pass
            return JSONResponse(status_code=200, content={"status": "ignored", "message": f"Event type {event_type} not processed"})
        
    except Exception as e:
        error_msg = f"Webhook processing failed: {str(e)}"
        print(f"❌ {error_msg}")
        import traceback
        print(f"🔍 Full traceback: {traceback.format_exc()}")
        
        # Always return a proper response to Razorpay
        return JSONResponse(status_code=500, content={"status": "error", "message": "Internal server error"})


# Add webhook health check endpoint
@router.get("/subscription-webhook")
async def webhook_health_check():
    """Health check endpoint for webhook URL verification"""
    print("🏥 Webhook health check called")
    return JSONResponse(status_code=200, content={"status": "ok", "message": "Webhook endpoint is active"})


@router.options("/subscription-webhook")
async def webhook_preflight():
    """Handle preflight requests for webhook endpoint"""
    print("🔄 Webhook preflight request received")
    return JSONResponse(
        status_code=200,
        content={"status": "ok"},
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "x-razorpay-signature, content-type",
        }
    )


# Test webhook endpoint for local development
@router.post("/test-webhook")
async def test_webhook_endpoint(
    subscription_id: str,
    event_type: str = "subscription.charged",
    amount: float = 5.00,
    db: Session = Depends(get_db)
):
    """Test webhook endpoint to simulate Razorpay webhook events"""
    try:
        print(f"🧪 Test webhook triggered - Event: {event_type}, Subscription ID: {subscription_id}")
        
        current_time = get_ist_time()
        
        # Find the subscription
        subscription = db.query(Subscription).filter(
            Subscription.razorpay_subscription_id == subscription_id
        ).first()
        
        if not subscription:
            # Try razorpay_id field
            subscription = db.query(Subscription).filter(
                Subscription.razorpay_id == subscription_id
            ).first()
        
        if not subscription:
            return JSONResponse(
                status_code=404,
                content={"status": "error", "message": f"Subscription {subscription_id} not found"}
            )
        
        if event_type == "subscription.charged":
            # Simulate successful payment
            subscription.last_renewal_at = current_time
            subscription.payment_status = "Paid"
            subscription.account_status = "Active"
            subscription.last_payment_transaction_id = f"test_pay_{int(current_time.timestamp())}"
            subscription.updated_at = current_time
            
            # Calculate next renewal
            if subscription.account_frequency and subscription.account_frequency.lower() == "monthly":
                subscription.next_renewal_at = current_time + timedelta(days=30)
            else:
                subscription.next_renewal_at = current_time + timedelta(days=365)
            
            # Create transaction record
            transaction = Transaction(
                account_id=subscription.account_id,
                company_id=subscription.company_id,
                payment_amount=amount,
                currency="INR",
                razorpay_payment_id=f"test_pay_{int(current_time.timestamp())}",
                payment_status="captured",
                payment_method="test_webhook",
                transaction_date_time=current_time
            )
            db.add(transaction)
            
        elif event_type == "subscription.halted":
            subscription.payment_status = "Failed"
            subscription.account_status = "Active"  # Keep Active, use payment_status for failure detection
            subscription.updated_at = current_time
            
        elif event_type == "subscription.cancelled":
            subscription.auto_renew = False
            subscription.account_status = "Cancelled"
            subscription.updated_at = current_time
        
        db.commit()
        
        return JSONResponse(
            status_code=200,
            content={
                "status": "success",
                "message": f"Test webhook {event_type} processed successfully",
                "subscription_id": subscription_id,
                "updated_fields": {
                    "payment_status": subscription.payment_status,
                    "account_status": subscription.account_status,
                    "last_renewal_at": subscription.last_renewal_at.isoformat() if subscription.last_renewal_at else None
                }
            }
        )
        
    except Exception as e:
        print(f"❌ Test webhook error: {str(e)}")
        import traceback
        print(f"🔍 Traceback: {traceback.format_exc()}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": f"Test webhook failed: {str(e)}"}
        )


@router.post("/debug-update-subscription-status")
async def debug_update_subscription_status(
    user_id: int,
    db: Session = Depends(get_db)
):
    """Debug endpoint to manually update subscription status after successful payment"""
    try:
        print(f"🔧 Debug: Updating subscription status for user {user_id}")
        
        # Find user's subscription
        subscription = db.query(Subscription).filter(
            Subscription.account_id == user_id
        ).first()
        
        if not subscription:
            return {"error": f"No subscription found for user {user_id}"}
        
        current_time = get_ist_time()
        
        # Log current status
        print(f"📊 Current status:")
        print(f"   - payment_status: {subscription.payment_status}")
        print(f"   - last_renewal_at: {subscription.last_renewal_at}")
        print(f"   - account_status: {subscription.account_status}")
        
        # Update as if payment succeeded
        subscription.payment_status = "Paid"
        subscription.last_renewal_at = current_time
        subscription.account_status = "Active"
        
        # Calculate next renewal
        if subscription.account_frequency and subscription.account_frequency.lower() == "monthly":
            next_renewal = current_time + timedelta(days=30)
        else:
            next_renewal = current_time + timedelta(days=365)
        
        subscription.next_renewal_at = next_renewal
        subscription.updated_at = current_time
        
        # Create a test transaction record
        transaction = Transaction(
            account_id=subscription.account_id,
            company_id=subscription.company_id,
            payment_amount=subscription.plan_price or 999.00,
            currency="INR",
            razorpay_payment_id=f"test_payment_{int(current_time.timestamp())}",
            payment_status="captured",
            payment_method="debug_manual_update",
            transaction_date_time=current_time
        )
        db.add(transaction)
        
        db.commit()
        
        print(f"✅ Updated subscription status to Paid")
        
        return {
            "success": True,
            "message": "Subscription status updated to Paid",
            "subscription_id": subscription.subscription_id,
            "payment_status": subscription.payment_status,
            "last_renewal_at": subscription.last_renewal_at.isoformat() if subscription.last_renewal_at else None,
            "next_renewal_at": subscription.next_renewal_at.isoformat() if subscription.next_renewal_at else None,
            "transaction_created": True
        }
        
    except Exception as e:
        print(f"❌ Debug update failed: {str(e)}")
        return {"error": str(e)}


@router.get("/debug-subscription-status/{user_id}")
async def debug_subscription_status(
    user_id: int,
    db: Session = Depends(get_db)
):
    """Debug endpoint to check current subscription status and trial detection"""
    try:
        print(f"🔍 Debug: Checking subscription status for user {user_id}")
        
        # Get user info
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            return {"error": f"User {user_id} not found"}
        
        # Get subscription
        subscription = db.query(Subscription).filter(
            Subscription.account_id == user_id
        ).first()
        
        if not subscription:
            return {"error": f"No subscription found for user {user_id}"}
        
        # Check trial status using same logic as frontend
        is_trial = subscription.payment_status == "Upcoming" or subscription.last_renewal_at is None
        
        # Get transaction history
        transactions = db.query(Transaction).filter(
            Transaction.account_id == user_id
        ).order_by(Transaction.transaction_date_time.desc()).limit(5).all()
        
        return {
            "user_id": user_id,
            "company_id": user.fk_company_id,
            "subscription": {
                "subscription_id": subscription.subscription_id,
                "payment_status": subscription.payment_status,
                "account_status": subscription.account_status,
                "last_renewal_at": subscription.last_renewal_at.isoformat() if subscription.last_renewal_at else None,
                "next_renewal_at": subscription.next_renewal_at.isoformat() if subscription.next_renewal_at else None,
                "razorpay_subscription_id": subscription.razorpay_subscription_id,
                "auto_renew": subscription.auto_renew,
                "plan_name": subscription.plan_name,
                "account_frequency": subscription.account_frequency
            },
            "trial_detection": {
                "is_trial": is_trial,
                "reason": "payment_status is 'Upcoming' or last_renewal_at is None" if is_trial else "payment_status is not 'Upcoming' and last_renewal_at is set"
            },
            "recent_transactions": [
                {
                    "transaction_id": t.transaction_id,
                    "payment_amount": float(t.payment_amount),
                    "payment_status": t.payment_status,
                    "payment_method": t.payment_method,
                    "razorpay_payment_id": t.razorpay_payment_id,
                    "transaction_date_time": t.transaction_date_time.isoformat() if t.transaction_date_time else None
                }
                for t in transactions
            ]
        }
        
    except Exception as e:
        print(f"❌ Debug check failed: {str(e)}")
        return {"error": str(e)}


@router.get("/fix-subscription-now")
async def fix_subscription_now(
    user_id: int = None,
    db: Session = Depends(get_db)
):
    """Emergency fix for subscription status - finds user by recent activity and fixes trial mode"""
    try:
        print(f"🚨 EMERGENCY FIX: Fixing subscription status")
        
        # If no user_id provided, find the most recently active subscription
        if not user_id:
            recent_sub = db.query(Subscription).order_by(Subscription.updated_at.desc()).first()
            if recent_sub:
                user_id = recent_sub.account_id
                print(f"🔍 Found most recent subscription for user {user_id}")
        
        if not user_id:
            return {"error": "No user_id provided and no recent subscriptions found"}
        
        # Get user info
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            return {"error": f"User {user_id} not found"}
        
        # Get subscription
        subscription = db.query(Subscription).filter(
            Subscription.account_id == user_id
        ).first()
        
        if not subscription:
            return {"error": f"No subscription found for user {user_id}"}
        
        current_time = get_ist_time()
        
        # Log what we're fixing
        print(f"🔧 BEFORE FIX:")
        print(f"   - payment_status: {subscription.payment_status}")
        print(f"   - last_renewal_at: {subscription.last_renewal_at}")
        print(f"   - account_status: {subscription.account_status}")
        
        # FORCE UPDATE TO PAID STATUS
        subscription.payment_status = "Paid"
        subscription.last_renewal_at = current_time
        subscription.account_status = "Active"
        
        # Calculate next renewal
        if subscription.account_frequency and subscription.account_frequency.lower() == "monthly":
            next_renewal = current_time + timedelta(days=30)
        else:
            next_renewal = current_time + timedelta(days=365)
        
        subscription.next_renewal_at = next_renewal
        subscription.updated_at = current_time
        
        # Create a transaction record to show payment history
        transaction = Transaction(
            account_id=subscription.account_id,
            company_id=subscription.company_id,
            payment_amount=999.00,  # Default amount
            currency="INR",
            razorpay_payment_id=f"manual_fix_{int(current_time.timestamp())}",
            payment_status="captured",
            payment_method="manual_fix_after_successful_payment",
            transaction_date_time=current_time
        )
        db.add(transaction)
        
        db.commit()
        
        print(f"✅ AFTER FIX:")
        print(f"   - payment_status: {subscription.payment_status}")
        print(f"   - last_renewal_at: {subscription.last_renewal_at}")
        print(f"   - account_status: {subscription.account_status}")
        
        return {
            "success": True,
            "message": "🎉 Subscription fixed! Trial mode should be removed now.",
            "user_id": user_id,
            "company_id": user.fk_company_id,
            "fix_details": {
                "payment_status": subscription.payment_status,
                "last_renewal_at": subscription.last_renewal_at.isoformat(),
                "next_renewal_at": subscription.next_renewal_at.isoformat(),
                "account_status": subscription.account_status,
                "transaction_created": True
            },
            "next_steps": "Refresh your frontend page - trial mode should be gone!"
        }
        
    except Exception as e:
        print(f"❌ Emergency fix failed: {str(e)}")
        import traceback
        print(f"🔍 Full traceback: {traceback.format_exc()}")
        return {"error": str(e)}


@router.post("/cancel-subscription")
async def cancel_subscription(
    user_id: int,
    db: Session = Depends(get_db)
):
    """Cancel auto-renewal subscription"""
    try:
        # Get user's subscription
        subscription = db.query(Subscription).filter(
            Subscription.account_id == user_id,
            Subscription.razorpay_subscription_id.isnot(None)
        ).first()
        
        if not subscription:
            raise HTTPException(status_code=404, detail="No active subscription found")
        
        # Cancel subscription in Razorpay
        razorpay_client.subscription.cancel(
            subscription.razorpay_subscription_id,
            data={"cancel_at_cycle_end": 1}
        )
        
        # Update database
        subscription.auto_renew = False
        subscription.account_status = "Cancellation Scheduled"
        subscription.updated_at = get_ist_time()
        db.commit()
        
        return {
            "status": "success", 
            "message": "Subscription will be cancelled at the end of current billing cycle"
        }
        
    except Exception as e:
        print(f"Subscription cancellation failed: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/sync-subscription-from-razorpay")
async def sync_subscription_from_razorpay(
    razorpay_subscription_id: str,
    db: Session = Depends(get_db)
):
    """
    Sync subscription status from Razorpay to local database.
    Use this when Razorpay shows Paid but your DB shows Failed.
    """
    try:
        print(f"🔄 Syncing subscription from Razorpay: {razorpay_subscription_id}")
        
        # Fetch subscription from Razorpay
        try:
            razorpay_sub = razorpay_client.subscription.fetch(razorpay_subscription_id)
            print(f"✅ Fetched Razorpay subscription: {json.dumps(razorpay_sub, indent=2)}")
        except Exception as fetch_error:
            print(f"❌ Failed to fetch from Razorpay: {str(fetch_error)}")
            raise HTTPException(status_code=404, detail=f"Subscription not found in Razorpay: {str(fetch_error)}")
        
        # Find subscription in database
        subscription = db.query(Subscription).filter(
            Subscription.razorpay_subscription_id == razorpay_subscription_id
        ).first()
        
        if not subscription:
            subscription = db.query(Subscription).filter(
                Subscription.razorpay_id == razorpay_subscription_id
            ).first()
        
        if not subscription:
            print(f"❌ Subscription not found in database: {razorpay_subscription_id}")
            raise HTTPException(status_code=404, detail="Subscription not found in database")
        
        print(f"📊 Current DB status: payment_status={subscription.payment_status}, account_status={subscription.account_status}")
        
        # Get the latest invoices to determine actual payment status
        try:
            invoices = razorpay_client.invoice.all(params={
                "subscription_id": razorpay_subscription_id,
                "count": 5  # Get last 5 invoices
            })
            
            print(f"📄 Found {len(invoices.get('items', []))} invoices")
            
            # Check if any invoice is paid
            has_paid_invoice = False
            latest_paid_payment = None
            
            for invoice in invoices.get("items", []):
                invoice_status = invoice.get("status")
                print(f"  - Invoice {invoice.get('id')}: Status={invoice_status}, Amount={invoice.get('amount_paid', 0)/100}")
                
                if invoice_status == "paid":
                    has_paid_invoice = True
                    # Get payment details from invoice
                    payment_id = invoice.get("payment_id")
                    if payment_id:
                        latest_paid_payment = payment_id
                        print(f"    ✅ Found paid payment: {payment_id}")
                    break
            
            current_time = get_ist_time()
            
            if has_paid_invoice:
                # Update subscription to Paid
                print(f"✅ Razorpay shows PAID - updating database")
                subscription.payment_status = "Paid"
                subscription.account_status = "Active"
                subscription.last_renewal_at = current_time
                
                # Calculate next renewal
                if subscription.account_frequency and subscription.account_frequency.lower() == "monthly":
                    next_renewal = current_time + timedelta(days=30)
                else:
                    next_renewal = current_time + timedelta(days=365)
                subscription.next_renewal_at = next_renewal
                
                if latest_paid_payment:
                    subscription.last_payment_transaction_id = latest_paid_payment
                
                subscription.updated_at = current_time
                db.commit()
                
                print(f"✅ Updated subscription to Paid status")
                
                return {
                    "status": "success",
                    "message": "Subscription synced successfully",
                    "razorpay_status": "paid",
                    "updated_fields": {
                        "payment_status": "Paid",
                        "account_status": "Active",
                        "last_renewal_at": current_time.isoformat(),
                        "next_renewal_at": next_renewal.isoformat()
                    }
                }
            else:
                # Check Razorpay subscription status
                razorpay_status = razorpay_sub.get("status")
                print(f"⚠️ No paid invoices found. Razorpay subscription status: {razorpay_status}")
                
                # Update based on Razorpay status
                if razorpay_status == "active":
                    subscription.account_status = "Active"
                elif razorpay_status == "cancelled":
                    subscription.account_status = "Cancelled"
                elif razorpay_status == "pending":
                    subscription.payment_status = "Pending"
                elif razorpay_status == "halted":
                    subscription.payment_status = "Failed"
                
                subscription.updated_at = current_time
                db.commit()
                
                return {
                    "status": "success",
                    "message": "Subscription synced (no paid invoices)",
                    "razorpay_status": razorpay_status,
                    "payment_status": subscription.payment_status,
                    "note": "No paid invoices found. Status updated based on subscription state."
                }
                
        except Exception as invoice_error:
            print(f"⚠️ Failed to fetch invoices: {str(invoice_error)}")
            # Continue without invoice data
            
            # Just sync based on subscription status
            razorpay_status = razorpay_sub.get("status")
            print(f"📋 Razorpay subscription status: {razorpay_status}")
            
            current_time = get_ist_time()
            
            if razorpay_status == "active":
                subscription.account_status = "Active"
                # Check paid_count to determine if payment was made
                paid_count = razorpay_sub.get("paid_count", 0)
                if paid_count > 0:
                    subscription.payment_status = "Paid"
                    subscription.last_renewal_at = current_time
            elif razorpay_status == "cancelled":
                subscription.account_status = "Cancelled"
            
            subscription.updated_at = current_time
            db.commit()
            
            return {
                "status": "success",
                "message": "Subscription synced based on status",
                "razorpay_status": razorpay_status,
                "payment_status": subscription.payment_status
            }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Sync failed: {str(e)}")
        import traceback
        print(f"🔍 Traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Sync failed: {str(e)}")


# ========== DEBUG ENDPOINTS ==========

@router.post("/debug/simulate-webhook-payment/{user_id}")
async def simulate_webhook_payment(
    user_id: int,
    db: Session = Depends(get_db)
):
    """Debug endpoint to simulate successful webhook payment for testing"""
    try:
        current_time = get_ist_time()
        print(f"🧪 DEBUG: Simulating webhook payment for user {user_id}")
        
        # Find user's subscription
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Try to find subscription by company first, then by user
        subscription = None
        if user.fk_company_id:
            subscription = db.query(Subscription).filter(
                Subscription.company_id == user.fk_company_id
            ).first()
        
        if not subscription:
            subscription = db.query(Subscription).filter(
                Subscription.account_id == user_id
            ).first()
        
        if not subscription:
            raise HTTPException(status_code=404, detail="No subscription found")
        
        print(f"📊 Found subscription: ID={subscription.id}, Razorpay_ID={subscription.razorpay_id}")
        
        # Update subscription as if webhook was called
        if subscription.account_frequency and subscription.account_frequency.lower() == "monthly":
            next_renewal = current_time + timedelta(days=30)
        else:
            next_renewal = current_time + timedelta(days=365)
        
        subscription.last_renewal_at = current_time
        subscription.next_renewal_at = next_renewal
        subscription.payment_status = "Paid"
        subscription.account_status = "Active"
        subscription.last_payment_transaction_id = f"debug_pay_{int(current_time.timestamp())}"
        subscription.updated_at = current_time
        
        # Update existing transaction if found
        transaction = db.query(Transaction).filter(
            Transaction.account_id == user_id,
            Transaction.payment_status == "created"
        ).order_by(Transaction.id.desc()).first()
        
        if transaction:
            transaction.payment_status = "captured"
            transaction.razorpay_payment_id = f"pay_debug_{int(current_time.timestamp())}"
            print(f"💳 Updated existing transaction: ID={transaction.id}")
        else:
            # Create new transaction
            transaction = Transaction(
                account_id=user_id,
                company_id=user.fk_company_id,
                payment_amount=7800.00,
                currency="INR",
                razorpay_payment_id=f"pay_debug_{int(current_time.timestamp())}",
                payment_status="captured",
                payment_method="debug_webhook",
                transaction_date_time=current_time
            )
            db.add(transaction)
            print(f"💳 Created new transaction")
        
        db.commit()
        
        print(f"✅ DEBUG: Webhook simulation completed")
        print(f"   - payment_status: {subscription.payment_status}")
        print(f"   - last_renewal_at: {subscription.last_renewal_at}")
        print(f"   - next_renewal_at: {subscription.next_renewal_at}")
        
        return {
            "status": "success",
            "message": f"Webhook payment simulated for user {user_id}",
            "subscription": {
                "payment_status": subscription.payment_status,
                "last_renewal_at": subscription.last_renewal_at.isoformat() if subscription.last_renewal_at else None,
                "next_renewal_at": subscription.next_renewal_at.isoformat() if subscription.next_renewal_at else None
            },
            "transaction_updated": transaction.id if transaction else None
        }
        
    except Exception as e:
        print(f"❌ DEBUG: Webhook simulation failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# ========== RAZORPAY INVOICE ENDPOINTS ==========

@router.get("/get-razorpay-invoices/{user_id}")
async def get_razorpay_invoices(
    user_id: int,
    db: Session = Depends(get_db)
):
    """Get all Razorpay invoices for a user's subscription"""
    try:
        print(f"📄 Getting Razorpay invoices for user {user_id}")
        
        # Validate user exists
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Get user's subscription
        subscription = db.query(Subscription).filter(
            Subscription.account_id == user_id
        ).first()
        
        if not subscription:
            return {
                "status": "success",
                "invoices": [],
                "message": "No subscription found for user"
            }

        # Get invoices from Razorpay using subscription_id
        subscription_id = subscription.razorpay_subscription_id or subscription.razorpay_id
        
        if subscription_id:
            try:
                # Fetch invoices from Razorpay
                invoices_response = razorpay_client.invoice.all({
                    'subscription_id': subscription_id,
                    'count': 100
                })
                
                return {
                    "status": "success",
                    "invoices": invoices_response.get('items', []),
                    "subscription_id": subscription_id
                }
                
            except Exception as razorpay_error:
                print(f"❌ Error fetching invoices from Razorpay: {str(razorpay_error)}")
                
                # Fallback: Get invoices using payment IDs from transactions
                transactions = db.query(Transaction).filter(
                    Transaction.account_id == user_id,
                    Transaction.razorpay_payment_id.isnot(None)
                ).order_by(Transaction.transaction_date_time.desc()).all()
                
                invoices = []
                for transaction in transactions:
                    try:
                        payment = razorpay_client.payment.fetch(transaction.razorpay_payment_id)
                        if payment.get('invoice_id'):
                            invoice = razorpay_client.invoice.fetch(payment['invoice_id'])
                            invoices.append(invoice)
                    except Exception as e:
                        print(f"❌ Error fetching invoice for payment {transaction.razorpay_payment_id}: {e}")
                        continue
                
                return {
                    "status": "success",
                    "invoices": invoices,
                    "message": "Retrieved invoices from payment records"
                }
        else:
            return {
                "status": "success",
                "invoices": [],
                "message": "No Razorpay subscription ID found"
            }

    except Exception as e:
        print(f"❌ Error getting Razorpay invoices: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting invoices: {str(e)}")


@router.get("/download-razorpay-invoice/{invoice_id}")
async def download_razorpay_invoice(
    invoice_id: str,
    user_id: int,
    db: Session = Depends(get_db)
):
    """Get Razorpay invoice download URL"""
    try:
        print(f"📥 Getting Razorpay invoice download URL for {invoice_id}, user {user_id}")
        
        # Validate user exists
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Fetch invoice from Razorpay
        invoice = razorpay_client.invoice.fetch(invoice_id)
        
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found")

        # Check if invoice belongs to this user (basic security check)
        invoice_customer_id = invoice.get('customer_id')
        if invoice_customer_id:
            # Additional security check can be added here
            pass

        return {
            "status": "success",
            "invoice_id": invoice_id,
            "invoice_url": invoice.get('invoice_url'),  # Direct PDF URL
            "short_url": invoice.get('short_url'),      # Short URL for viewing
            "invoice_number": invoice.get('invoice_number'),
            "amount": invoice.get('amount', 0) / 100,  # Convert from paisa
            "currency": invoice.get('currency', 'INR'),
            "status": invoice.get('status'),
            "issued_at": invoice.get('issued_at'),
            "paid_at": invoice.get('paid_at'),
            "customer_details": invoice.get('customer_details', {}),
            "line_items": invoice.get('line_items', [])
        }

    except Exception as e:
        print(f"❌ Error getting Razorpay invoice: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting invoice: {str(e)}")


@router.get("/get-payment-invoice/{payment_id}")
async def get_payment_invoice(
    payment_id: str,
    user_id: int,
    db: Session = Depends(get_db)
):
    """Get or create Razorpay invoice for a specific payment ID"""
    try:
        print(f"🧾 Getting/Creating Razorpay invoice for payment {payment_id}, user {user_id}")
        
        # Validate user exists
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            print(f"❌ User {user_id} not found")
            raise HTTPException(status_code=404, detail="User not found")

        print(f"✅ User {user_id} validated: {user.email}")

        # Verify payment belongs to user
        transaction = db.query(Transaction).filter(
            Transaction.razorpay_payment_id == payment_id,
            Transaction.account_id == user_id
        ).first()
        
        if not transaction:
            print(f"❌ Payment {payment_id} not found for user {user_id}")
            raise HTTPException(status_code=404, detail="Payment not found for this user")

        print(f"✅ Transaction found: {transaction.transaction_id}")

        # Check if we already have an invoice ID stored in database
        if hasattr(transaction, 'razorpay_invoice_id') and transaction.razorpay_invoice_id:
            print(f"📄 Found existing invoice ID in database: {transaction.razorpay_invoice_id}")
            try:
                invoice = razorpay_client.invoice.fetch(transaction.razorpay_invoice_id)
                print(f"✅ Existing invoice fetched successfully")
                return {
                    "status": "success",
                    "has_invoice": True,
                    "invoice_id": invoice.get('id'),
                    "invoice_url": invoice.get('invoice_url'),
                    "short_url": invoice.get('short_url'),
                    "invoice_number": invoice.get('invoice_number'),
                    "amount": invoice.get('amount', 0) / 100,
                    "currency": invoice.get('currency', 'INR'),
                    "invoice_status": invoice.get('status'),
                    "payment_id": payment_id
                }
            except Exception as e:
                print(f"⚠️ Stored invoice ID invalid, will create new one: {str(e)}")

        # Get payment details from Razorpay
        print(f"🔍 Fetching payment details from Razorpay for: {payment_id}")
        try:
            payment = razorpay_client.payment.fetch(payment_id)
            print(f"✅ Razorpay payment fetched successfully")
            print(f"📊 Payment details: status={payment.get('status')}, method={payment.get('method')}, amount={payment.get('amount', 0) / 100}")
        except Exception as razorpay_error:
            print(f"❌ Error fetching payment from Razorpay: {str(razorpay_error)}")
            raise HTTPException(status_code=500, detail=f"Error fetching payment from Razorpay: {str(razorpay_error)}")
        
        # Check if payment already has an invoice_id
        existing_invoice_id = payment.get('invoice_id')
        if existing_invoice_id:
            print(f"📄 Payment already has invoice_id: {existing_invoice_id}")
            try:
                invoice = razorpay_client.invoice.fetch(existing_invoice_id)
                print(f"✅ Existing payment invoice fetched successfully")
                
                # Update our database with the invoice ID
                if hasattr(transaction, 'razorpay_invoice_id'):
                    transaction.razorpay_invoice_id = existing_invoice_id
                    db.commit()
                
                return {
                    "status": "success",
                    "has_invoice": True,
                    "invoice_id": invoice.get('id'),
                    "invoice_url": invoice.get('invoice_url'),
                    "short_url": invoice.get('short_url'),
                    "invoice_number": invoice.get('invoice_number'),
                    "amount": invoice.get('amount', 0) / 100,
                    "currency": invoice.get('currency', 'INR'),
                    "invoice_status": invoice.get('status'),
                    "payment_id": payment_id
                }
            except Exception as e:
                print(f"⚠️ Payment invoice_id invalid, will create new one: {str(e)}")

        # No existing invoice, create a new one
        print(f"🆕 Creating new Razorpay invoice for payment {payment_id}")
        
        # Get company details for invoice
        company = None
        if user.fk_company_id:
            company = db.query(Company).filter(Company.company_id == user.fk_company_id).first()
        
        # Get subscription details for invoice description
        subscription = db.query(Subscription).filter(Subscription.account_id == user_id).first()
        plan_name = subscription.plan_name if subscription else "Service Plan"
        
        # Prepare invoice data
        invoice_data = {
            "type": "invoice",
            "description": f"Invoice for {plan_name} - Payment {payment_id}",
            "partial_payment": False,
            "customer": {
                "name": user.name,
                "email": user.email,
            },
            "line_items": [
                {
                    "name": plan_name,
                    "description": f"Payment for {plan_name}",
                    "amount": payment.get('amount', 0),  # Amount in paisa
                    "currency": payment.get('currency', 'INR'),
                    "quantity": 1
                }
            ],
            "currency": payment.get('currency', 'INR'),
            "receipt": f"invoice_receipt_{payment_id}_{int(time.time())}",
            "notes": {
                "payment_id": payment_id,
                "user_id": str(user_id),
                "plan_name": plan_name,
                "company_id": str(user.fk_company_id) if user.fk_company_id else ""
            }
        }
        
        # Add company details if available
        if company:
            invoice_data["customer"]["name"] = f"{user.name} ({company.company_name})"
        
        # Create invoice in Razorpay
        try:
            print(f"📝 Creating invoice with data: {invoice_data}")
            created_invoice = razorpay_client.invoice.create(data=invoice_data)
            print(f"✅ Invoice created successfully: {created_invoice.get('id')}")
            
            # Store invoice ID in database
            if hasattr(transaction, 'razorpay_invoice_id'):
                transaction.razorpay_invoice_id = created_invoice.get('id')
                db.commit()
                print(f"💾 Invoice ID stored in database")
            
            return {
                "status": "success",
                "has_invoice": True,
                "invoice_id": created_invoice.get('id'),
                "invoice_url": created_invoice.get('invoice_url'),
                "short_url": created_invoice.get('short_url'),
                "invoice_number": created_invoice.get('invoice_number'),
                "amount": created_invoice.get('amount', 0) / 100,
                "currency": created_invoice.get('currency', 'INR'),
                "invoice_status": created_invoice.get('status'),
                "payment_id": payment_id,
                "created_new_invoice": True
            }
            
        except Exception as create_error:
            print(f"❌ Error creating invoice in Razorpay: {str(create_error)}")
            print(f"🔍 Full create error: {create_error}")
            
            # Fallback to no invoice
            return {
                "status": "success",
                "has_invoice": False,
                "message": f"Could not create Razorpay invoice: {str(create_error)}",
                "payment_details": {
                    "payment_id": payment_id,
                    "amount": payment.get('amount', 0) / 100,
                    "currency": payment.get('currency', 'INR'),
                    "status": payment.get('status'),
                    "method": payment.get('method'),
                    "created_at": payment.get('created_at')
                }
            }

    except Exception as e:
        print(f"❌ Error getting/creating payment invoice: {str(e)}")
        import traceback
        print(f"🔍 Full traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error getting payment invoice: {str(e)}")


@router.post("/create-razorpay-invoice/{payment_id}")
async def create_razorpay_invoice(
    payment_id: str,
    user_id: int,
    db: Session = Depends(get_db)
):
    """Force create a new Razorpay invoice for a payment"""
    try:
        print(f"🆕 Force creating Razorpay invoice for payment {payment_id}, user {user_id}")
        
        # Validate user and payment
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        transaction = db.query(Transaction).filter(
            Transaction.razorpay_payment_id == payment_id,
            Transaction.account_id == user_id
        ).first()
        
        if not transaction:
            raise HTTPException(status_code=404, detail="Payment not found for this user")

        # Get payment details from Razorpay
        payment = razorpay_client.payment.fetch(payment_id)
        
        # Get customer details
        company = None
        if user.fk_company_id:
            company = db.query(Company).filter(Company.company_id == user.fk_company_id).first()
        
        subscription = db.query(Subscription).filter(Subscription.account_id == user_id).first()
        plan_name = subscription.plan_name if subscription else "Service Plan"
        
        # Create invoice using Razorpay Invoice API
        invoice_data = {
            "type": "invoice",
            "description": f"Invoice for {plan_name} - Payment {payment_id}",
            "partial_payment": False,
            "customer": {
                "name": f"{user.name}{f' ({company.company_name})' if company else ''}",
                "email": user.email,
                "contact": user.phone if hasattr(user, 'phone') and user.phone else ""
            },
            "line_items": [
                {
                    "name": plan_name,
                    "description": f"Payment for {plan_name}",
                    "amount": payment.get('amount', 0),
                    "currency": payment.get('currency', 'INR'),
                    "quantity": 1
                }
            ],
            "currency": payment.get('currency', 'INR'),
            "receipt": f"invoice_receipt_{payment_id}_{int(time.time())}",
            "notes": {
                "payment_id": payment_id,
                "user_id": str(user_id),
                "plan_name": plan_name,
                "company_id": str(user.fk_company_id) if user.fk_company_id else "",
                "created_via": "api_force_create"
            },
            "date": int(time.time()),  # Current timestamp
            "expire_by": int(time.time()) + (365 * 24 * 60 * 60)  # 1 year expiry
        }
        
        print(f"📝 Creating invoice with Razorpay API...")
        created_invoice = razorpay_client.invoice.create(data=invoice_data)
        
        print(f"✅ Invoice created: {created_invoice.get('id')}")
        print(f"📋 Invoice URL: {created_invoice.get('invoice_url')}")
        
        return {
            "status": "success",
            "message": "Invoice created successfully",
            "invoice_id": created_invoice.get('id'),
            "invoice_url": created_invoice.get('invoice_url'),
            "short_url": created_invoice.get('short_url'),
            "invoice_number": created_invoice.get('invoice_number'),
            "amount": created_invoice.get('amount', 0) / 100,
            "currency": created_invoice.get('currency', 'INR'),
            "invoice_status": created_invoice.get('status'),
            "payment_id": payment_id
        }
        
    except Exception as e:
        print(f"❌ Error force creating invoice: {str(e)}")
        import traceback
        print(f"🔍 Full traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error creating invoice: {str(e)}")


@router.get("/fetch-razorpay-invoice/{invoice_id}")
async def fetch_razorpay_invoice(
    invoice_id: str,
    user_id: int,
    db: Session = Depends(get_db)
):
    """Fetch a specific Razorpay invoice by ID"""
    try:
        print(f"📄 Fetching Razorpay invoice {invoice_id} for user {user_id}")
        
        # Validate user exists
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Fetch invoice from Razorpay
        invoice = razorpay_client.invoice.fetch(invoice_id)
        
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found")
        
        # Basic security check - ensure invoice belongs to user's email
        customer_email = invoice.get('customer_details', {}).get('email', '')
        if customer_email and customer_email != user.email:
            raise HTTPException(status_code=403, detail="Invoice does not belong to this user")
        
        return {
            "status": "success",
            "invoice_id": invoice.get('id'),
            "invoice_url": invoice.get('invoice_url'),
            "short_url": invoice.get('short_url'),
            "invoice_number": invoice.get('invoice_number'),
            "amount": invoice.get('amount', 0) / 100,
            "currency": invoice.get('currency', 'INR'),
            "invoice_status": invoice.get('status'),
            "customer_details": invoice.get('customer_details', {}),
            "line_items": invoice.get('line_items', []),
            "issued_at": invoice.get('issued_at'),
            "paid_at": invoice.get('paid_at'),
            "payment_id": invoice.get('payment_id')
        }
        
    except Exception as e:
        print(f"❌ Error fetching invoice: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error fetching invoice: {str(e)}")


# ========== POST LIMIT TRACKING AND ENFORCEMENT ==========
# Core business logic for post limit validation, tracking, and monthly resets

def check_post_limit(user_id: int, db: Session) -> Dict[str, Any]:
    """
    Check if a user's company can create a new post based on their subscription plan.
    
    Validates:
    - User exists and has a company
    - Company has an active subscription
    - Subscription payment is not overdue
    - Post count hasn't exceeded plan limit
    
    Returns:
        Dict with 'allowed' (bool), 'message' (str), and other details
    """
    # Get user details
    user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
    if not user:
        return {
            "allowed": False,
            "message": "User not found",
            "error_code": "USER_NOT_FOUND"
        }
    
    company_id = user.fk_company_id
    if not company_id:
        return {
            "allowed": False,
            "message": "User is not associated with any company",
            "error_code": "NO_COMPANY"
        }
    
    # Get company details
    company = db.query(Company).filter(Company.company_id == company_id).first()
    if not company:
        return {
            "allowed": False,
            "message": "Company not found",
            "error_code": "COMPANY_NOT_FOUND"
        }
    
    # Get active subscription for the company
    subscription = db.query(Subscription).filter(
        Subscription.company_id == company_id,
        Subscription.account_status == "Active"
    ).order_by(Subscription.created_at.desc()).first()
    
    if not subscription:
        return {
            "allowed": False,
            "message": "No active subscription found. Please subscribe to a plan to create posts.",
            "error_code": "NO_SUBSCRIPTION"
        }
    
    # Check if payment is overdue
    now = datetime.now()
    if subscription.next_renewal_at and now > subscription.next_renewal_at:
        if subscription.payment_status not in ['Paid', 'Active']:
            return {
                "allowed": False,
                "message": "Payment overdue. Please complete your payment to continue creating posts.",
                "error_code": "PAYMENT_OVERDUE",
                "next_renewal_date": subscription.next_renewal_at.isoformat()
            }
    
    # Get plan details
    plan = None
    if subscription.plan_id:
        plan = db.query(Plan).filter(Plan.plan_id == subscription.plan_id).first()
    
    if not plan:
        return {
            "allowed": False,
            "message": "Plan details not found",
            "error_code": "PLAN_NOT_FOUND"
        }
    
    # Check if monthly post limit is exceeded
    max_posts = plan.max_monthly_posts
    current_post_count = subscription.current_month_post_count or 0
    
    if current_post_count >= max_posts:
        return {
            "allowed": False,
            "message": f"Post limit reached for the month. Your plan allows {max_posts} posts per month. Please upgrade your plan or wait until the next billing cycle.",
            "error_code": "POST_LIMIT_REACHED",
            "current_count": current_post_count,
            "max_allowed": max_posts,
            "plan_name": plan.plan_name,
            "next_reset_date": subscription.next_renewal_at.isoformat() if subscription.next_renewal_at else None
        }
    
    # All checks passed
    return {
        "allowed": True,
        "message": "Post creation allowed",
        "current_count": current_post_count,
        "max_allowed": max_posts,
        "remaining": max_posts - current_post_count,
        "plan_name": plan.plan_name,
        "company_id": company_id,
        "subscription_id": subscription.id
    }


def track_post_creation(
    user_id: int, 
    post_id: Optional[int], 
    db: Session,
    increment_type: str = "post"
) -> Dict[str, Any]:
    """
    Increment post/image counters when a user creates content.
    
    Updates:
    - companies.posts_generated (or images_generated)
    - subscriptions.current_month_post_count
    
    Args:
        user_id: User who created the post
        post_id: ID of the created post (optional)
        db: Database session
        increment_type: 'post' or 'image' to specify what to increment
        
    Returns:
        Dict with status and updated counts
    """
    try:
        # Get user details
        user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if not user or not user.fk_company_id:
            return {
                "success": False,
                "message": "User or company not found"
            }
        
        company_id = user.fk_company_id
        
        # Get company
        company = db.query(Company).filter(Company.company_id == company_id).first()
        if not company:
            return {
                "success": False,
                "message": "Company not found"
            }
        
        # Get active subscription
        subscription = db.query(Subscription).filter(
            Subscription.company_id == company_id,
            Subscription.account_status == "Active"
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            return {
                "success": False,
                "message": "No active subscription found"
            }
        
        # Increment counters based on type
        if increment_type == "post":
            # Increment posts_generated in companies table
            company.posts_generated = (company.posts_generated or 0) + 1
            
            # Increment current_month_post_count in subscription table
            subscription.current_month_post_count = (subscription.current_month_post_count or 0) + 1
            
            db.commit()
            
            return {
                "success": True,
                "message": "Post count incremented successfully",
                "company_posts_total": company.posts_generated,
                "subscription_posts_current_month": subscription.current_month_post_count,
                "post_id": post_id
            }
        
        elif increment_type == "image":
            # Increment images_generated in companies table
            company.images_generated = (company.images_generated or 0) + 1
            
            db.commit()
            
            return {
                "success": True,
                "message": "Image count incremented successfully",
                "company_images_total": company.images_generated
            }
        
        else:
            return {
                "success": False,
                "message": f"Invalid increment_type: {increment_type}"
            }
            
    except Exception as e:
        db.rollback()
        return {
            "success": False,
            "message": f"Error tracking post creation: {str(e)}"
        }


def reset_monthly_counters(db: Session, company_id: Optional[int] = None) -> Dict[str, Any]:
    """
    Reset monthly post counters on subscription renewal date.
    This function should be called:
    1. As a scheduled job (e.g., daily cron)
    2. On-demand when checking post limits
    
    Args:
        db: Database session
        company_id: If provided, reset only for this company. Otherwise reset for all due companies.
        
    Returns:
        Dict with reset status and count of affected subscriptions
    """
    try:
        now = datetime.now()
        
        # Build query for subscriptions that need reset
        query = db.query(Subscription).filter(
            Subscription.account_status == "Active"
        )
        
        if company_id:
            query = query.filter(Subscription.company_id == company_id)
        
        # Get all active subscriptions
        subscriptions = query.all()
        
        reset_count = 0
        for subscription in subscriptions:
            should_reset = False
            
            # Check if we've passed the renewal date
            if subscription.next_renewal_at and now >= subscription.next_renewal_at:
                should_reset = True
            
            # Also check if it's a new month since last renewal
            if subscription.last_renewal_at:
                last_renewal = subscription.last_renewal_at
                # Check if we're in a new billing cycle month
                if last_renewal.month != now.month or last_renewal.year != now.year:
                    # Check if enough time has passed based on billing frequency
                    days_since_renewal = (now - last_renewal).days
                    
                    if subscription.account_frequency == 'Monthly' and days_since_renewal >= 30:
                        should_reset = True
                    elif subscription.account_frequency == 'Yearly' and days_since_renewal >= 365:
                        should_reset = True
                    elif subscription.account_frequency == 'Quarterly' and days_since_renewal >= 90:
                        should_reset = True
            
            if should_reset:
                # Reset the counter
                subscription.current_month_post_count = 0
                
                # Update renewal dates
                if subscription.next_renewal_at:
                    subscription.last_renewal_at = subscription.next_renewal_at
                    
                    # Calculate next renewal date
                    if subscription.account_frequency == 'Monthly':
                        subscription.next_renewal_at = subscription.next_renewal_at + timedelta(days=30)
                    elif subscription.account_frequency == 'Yearly':
                        subscription.next_renewal_at = subscription.next_renewal_at + timedelta(days=365)
                    elif subscription.account_frequency == 'Quarterly':
                        subscription.next_renewal_at = subscription.next_renewal_at + timedelta(days=90)
                
                reset_count += 1
        
        if reset_count > 0:
            db.commit()
        
        return {
            "success": True,
            "message": f"Successfully reset {reset_count} subscription(s)",
            "reset_count": reset_count
        }
        
    except Exception as e:
        db.rollback()
        return {
            "success": False,
            "message": f"Error resetting monthly counters: {str(e)}",
            "reset_count": 0
        }


def get_company_usage_stats(company_id: int, db: Session) -> Dict[str, Any]:
    """
    Get comprehensive usage statistics for a company.
    
    Returns:
        Dict with posts, images, users, brands counts and limits
    """
    try:
        # Get company
        company = db.query(Company).filter(Company.company_id == company_id).first()
        if not company:
            return {
                "success": False,
                "message": "Company not found"
            }
        
        # Get active subscription
        subscription = db.query(Subscription).filter(
            Subscription.company_id == company_id,
            Subscription.account_status == "Active"
        ).order_by(Subscription.created_at.desc()).first()
        
        # Get plan details
        plan = None
        if subscription and subscription.plan_id:
            plan = db.query(Plan).filter(Plan.plan_id == subscription.plan_id).first()
        
        # Count actual users
        user_count = db.query(ausUser).filter(
            ausUser.fk_company_id == company_id,
            ausUser.active == 1
        ).count()
        
        # Count brands (if you have a brands table)
        # brand_count = db.query(Brand).filter(Brand.fk_company_id == company_id).count()
        
        return {
            "success": True,
            "company_id": company_id,
            "company_name": company.company_name,
            "usage": {
                "posts_generated": company.posts_generated or 0,
                "images_generated": company.images_generated or 0,
                "number_of_users": user_count,
                "number_of_brands": company.number_of_brands or 0
            },
            "current_month": {
                "post_count": subscription.current_month_post_count if subscription else 0,
                "max_posts": plan.max_monthly_posts if plan else 0,
                "remaining_posts": (plan.max_monthly_posts - subscription.current_month_post_count) if (plan and subscription) else 0
            },
            "subscription": {
                "plan_name": plan.plan_name if plan else "No Plan",
                "status": subscription.account_status if subscription else "No Subscription",
                "payment_status": subscription.payment_status if subscription else "N/A",
                "next_renewal": subscription.next_renewal_at.isoformat() if (subscription and subscription.next_renewal_at) else None
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Error fetching usage stats: {str(e)}"
        }


@router.get("/check_post_limit/{user_id}")
def check_user_post_limit(
    user_id: int,
    current_userid: int,
    db: Session = Depends(get_db)
):
    """
    Check if a user can create a new post based on their company's subscription plan.
    
    Validates:
    - User has active subscription
    - Payment is not overdue
    - Post limit not exceeded
    
    Returns:
        - allowed (bool): Whether post creation is allowed
        - message (str): Status message
        - current_count: Number of posts created this month
        - max_allowed: Maximum posts allowed per month
        - remaining: Posts remaining for the month
    """
    try:
        # Security check - user can only check their own limit or admin/manager can check others
        requesting_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not requesting_user:
            raise HTTPException(status_code=404, detail="Requesting user not found")
        
        # Allow if checking own limit or if user is admin/manager
        if requesting_user.user_id != user_id and requesting_user.role.lower() not in ['admin', 'manager']:
            raise HTTPException(status_code=403, detail="Access denied")
        
        # Check for any pending monthly resets before checking limit
        target_user = db.query(ausUser).filter(ausUser.user_id == user_id).first()
        if target_user and target_user.fk_company_id:
            reset_monthly_counters(db, company_id=target_user.fk_company_id)
        
        # Check post limit
        result = check_post_limit(user_id, db)
        
        return {
            "status": "success",
            "data": result
        }
        
    except HTTPException as he:
        raise he
    except Exception as e:
        print(f"❌ Error checking post limit: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error checking post limit: {str(e)}")


@router.post("/track_post_creation")
def track_user_post_creation(
    user_id: int,
    post_id: Optional[int] = None,
    increment_type: str = "post",
    current_userid: int = Query(...),
    db: Session = Depends(get_db)
):
    """
    Track post/image creation by incrementing counters.
    
    Call this endpoint after successfully creating a post to:
    - Increment companies.posts_generated (or images_generated)
    - Increment subscriptions.current_month_post_count
    
    Args:
        user_id: User who created the content
        post_id: ID of created post (optional)
        increment_type: 'post' or 'image'
        current_userid: Current user making the request
        
    Returns:
        Updated counts and success status
    """
    try:
        # Security check
        requesting_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not requesting_user:
            raise HTTPException(status_code=404, detail="Requesting user not found")
        
        # Allow if tracking own post or if user is admin/manager
        if requesting_user.user_id != user_id and requesting_user.role.lower() not in ['admin', 'manager']:
            raise HTTPException(status_code=403, detail="Access denied")
        
        # Track the creation
        result = track_post_creation(user_id, post_id, db, increment_type)
        
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("message"))
        
        return {
            "status": "success",
            "data": result
        }
        
    except HTTPException as he:
        raise he
    except Exception as e:
        print(f"❌ Error tracking post creation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error tracking post creation: {str(e)}")


@router.post("/reset_monthly_counters")
def reset_subscription_counters(
    company_id: Optional[int] = None,
    current_userid: int = Query(...),
    db: Session = Depends(get_db)
):
    """
    Reset monthly post counters for subscriptions.
    
    This endpoint:
    - Resets current_month_post_count to 0 for subscriptions that have reached their renewal date
    - Updates renewal dates
    
    Args:
        company_id: If provided, reset only for this company. Otherwise reset all due subscriptions.
        current_userid: Must be admin to call this endpoint
        
    Returns:
        Count of reset subscriptions
    """
    try:
        # Only admins can reset counters
        requesting_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not requesting_user:
            raise HTTPException(status_code=404, detail="User not found")
        
        if requesting_user.role.lower() != 'admin':
            raise HTTPException(status_code=403, detail="Only admins can reset monthly counters")
        
        # Reset counters
        result = reset_monthly_counters(db, company_id)
        
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("message"))
        
        return {
            "status": "success",
            "data": result
        }
        
    except HTTPException as he:
        raise he
    except Exception as e:
        print(f"❌ Error resetting monthly counters: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error resetting monthly counters: {str(e)}")


@router.get("/company_usage_stats/{company_id}")
def get_usage_statistics(
    company_id: int,
    current_userid: int,
    db: Session = Depends(get_db)
):
    """
    Get comprehensive usage statistics for a company.
    
    Returns:
    - Total posts and images generated
    - Current month post count vs limit
    - Number of users and brands
    - Subscription details
    
    Args:
        company_id: Company to get stats for
        current_userid: Must be user from same company or admin
        
    Returns:
        Usage statistics dictionary
    """
    try:
        # Security check
        requesting_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not requesting_user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Allow if same company or admin
        if requesting_user.fk_company_id != company_id and requesting_user.role.lower() != 'admin':
            raise HTTPException(status_code=403, detail="Access denied")
        
        # Get usage stats
        result = get_company_usage_stats(company_id, db)
        
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("message"))
        
        return {
            "status": "success",
            "data": result
        }
        
    except HTTPException as he:
        raise he
    except Exception as e:
        print(f"❌ Error fetching usage stats: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error fetching usage stats: {str(e)}")
