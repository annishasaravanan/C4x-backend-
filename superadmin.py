from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from sqlalchemy import text, func
from pydantic import BaseModel, EmailStr
from datetime import datetime
# Import all models that contain the `fk_company_id` field so we can remove
# associated data when a company is deleted. Make sure **not** to include
# `ausUser` or `Company` to avoid deleting users or the company record until
# the very end.
from models import (
    Company,
    ausUser,
    Log,
    ErrorLog,
    Post,
    Event,
    NewsItem,
    Parameter,
    Template,
    TemplatePosts,
    APICred,
    ApiManage,
    ApiGroup,
    Keyword,
    KeywordsQuestion,
    Hook,
    Idea,
    PostAnalysis,
    RelatedKeywordModel,
    IdeaModel,
    SocialMediaAnalysis,
    Brand,
    BProduct,
    Base,
    get_ist_time,
    CParameter,
    DeleteCompany
)

# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def _purge_company_related_records(db: Session, company_id: int):
    """Delete all records that reference the company via `fk_company_id`.

    We purposely exclude the `aus_users` and `companies` tables in this clean-up
    to preserve user accounts and handle the company deletion explicitly after
    the purge.
    """

    # The order matters for a few tables that themselves have dependants.
    # Delete children first (e.g., BProduct) and then parents (e.g., Brand).
    models_delete_order = [
        # Child tables first
        BProduct,

        # All other tables that have no further dependants or are safe to delete
        Log,
        ErrorLog,
        Post,
        Event,
        NewsItem,
        Parameter,
        TemplatePosts,
        Template,
        APICred,
        ApiManage,
        ApiGroup,
        Keyword,
        KeywordsQuestion,
        Hook,
        Idea,
        PostAnalysis,
        RelatedKeywordModel,
        IdeaModel,
        SocialMediaAnalysis,

        # Parent tables next
        Brand,
    ]

    for model in models_delete_order:
        # Use synchronize_session=False for efficiency with bulk deletes.
        db.query(model).filter(model.fk_company_id == company_id).delete(
            synchronize_session=False
        )
    # No commit here – let the calling context decide when to commit so that
    # all changes (including the final company delete) happen atomically.

# Data Models
class SuperAdminCreate(BaseModel):
    name: str
    email: EmailStr

class CompanyCreate(BaseModel):
    company_name: str
    company_type: Optional[str] = None
    description: Optional[str] = None

class CompanyResponse(BaseModel):
    company_id: int
    company_name: str
    company_type: Optional[str] = None
    description: Optional[str] = None
    active: bool
    date_created: datetime
    date_last_updated: datetime

class CompanyDescriptionUpdate(BaseModel):
    description: Optional[str] = None

def log_activity(db: Session, log_details: str, user_action: str, current_user: ausUser, user_id: Optional[int] = None, user_email: Optional[str] = None, user_name: Optional[str] = None, user_role: Optional[str] = None):
    """Helper function to log superadmin activities with minimal required fields"""
    log_entry = Log(
        log_details=log_details,
        user_action=user_action,
        current_userid=current_user.user_id,
        user_id=user_id,
        user_email=user_email,
        user_name=user_name,
        user_role=user_role
    )
    db.add(log_entry)
    db.commit()

def create_merged_router(
    get_db, 
    _ensure_superadmin,
    generate_password,
    hash_password,
    send_email
):
    router = APIRouter(
        prefix="", 
        tags=["Super Admin & Company Management"]
    )
    @router.get("/superadmins")
    def list_super_admins(
        current_userid: int,
        db: Session = Depends(get_db)
    ):
        current_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        _ensure_superadmin(current_user)

        query = text("SELECT * FROM aus_users WHERE LOWER(role) = 'superadmin'")
        result = db.execute(query)
        superadmins = result.fetchall()
        return {"superadmins": [dict(row._mapping) for row in superadmins]}

    @router.post("/superadmins")
    def add_super_admin(
        super_admin_data: SuperAdminCreate,
        current_userid: int,
        db: Session = Depends(get_db)
    ):
        current_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        _ensure_superadmin(current_user)
        
        raw_password = generate_password()
        hashed_password = hash_password(raw_password)

        new_superadmin = ausUser(
            email=super_admin_data.email,
            name=super_admin_data.name,
            role="superadmin",
            user_type="superadmin",
            accesses="read,write,admin",
            password_hash=hashed_password,
            active=1,
            profile_img=None,
        )

        db.add(new_superadmin)
        db.commit()
        db.refresh(new_superadmin)

        # Log the superadmin creation activity
        log_activity(
            db=db,
            log_details=f"SuperAdmin '{super_admin_data.name}' created by {current_user.name}",
            user_action="SuperAdmin Added",
            current_user=current_user,
            user_id=new_superadmin.user_id,
            user_email=new_superadmin.email,
            user_name=new_superadmin.name,
            user_role="superadmin"
        )

        email_subject = "Your SuperAdmin Account Has Been Created"
        email_body = f"""
<!DOCTYPE html>
<html>
<head>
    <title>SuperAdmin Account Created</title>
</head>
<body style="font-family: Arial, sans-serif; background-color: #f3f3f3; padding: 20px;">
    <div style="max-width: 600px; margin: auto; background-color: #ffffff; padding: 20px; border-radius: 8px; text-align: center;">
        <div style="background-color: #222F3A; padding: 20px; border-top-left-radius: 8px; border-top-right-radius: 8px; text-align: center;">
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                    <td align="center">
                        <img src="https://magic.c4xpulse.com/browser/assets/Pulse-Homepage/assets/images/c4xnewimg.png" alt="Logo" class="logo" style="height: 70px; width: 340px; vertical-align: middle;">
                        <span style="color: #ffffff; font-size: 24px; font-weight: bold; vertical-align: middle; margin-left: 10px;">Code4X Marketing</span>
                    </td>
                </tr>
            </table>
        </div>
        <div style="padding: 20px; text-align: left; color: #000000;">
            <h2 style="color: #000000;">Your SuperAdmin Account Has Been Created</h2>
            <p style="color: #000000;">Hello <strong>{super_admin_data.name}</strong>,</p>
            <p style="color: #000000;">Your SuperAdmin account has been successfully created in our system. Here are your login credentials:</p>
            <p style="color: #000000;"><strong>Username:</strong> <a href="mailto:{super_admin_data.email}">{super_admin_data.email}</a></p>
            <p><strong>Password:</strong> <span style="background-color: #f3f3f3; padding: 10px; border-radius: 5px; font-weight: bold;">{raw_password}</span></p>
            <p style="color: #000000;"><strong>Role:</strong> <span style="background-color: #e8f4fd; padding: 5px; border-radius: 3px;">SuperAdmin</span></p>
            <p style="color: #000000;"><strong>Access Level:</strong> <span style="background-color: #e8f4fd; padding: 5px; border-radius: 3px;">Full Administrative Access</span></p>
            <p>Please keep your credentials secure. As a SuperAdmin, you have full access to all system features and user management capabilities.</p>
        </div>
        <div style="padding: 20px; font-size: 14px; color: #000000;">
            <p>Regards,</p>
            <p style="color: #000000;"><strong>Code4X Marketing Team</strong></p>
        </div>
    </div>
</body>
</html>
        """

        email_response = send_email(super_admin_data.email, email_subject, email_body, db)

        if email_response:
            return {
                "message": "SuperAdmin created and email sent", 
                "superadmin_id": new_superadmin.user_id,
                "generated_password": raw_password
            }
        else:
            return {
                "message": "SuperAdmin created, but there was an error sending the email", 
                "superadmin_id": new_superadmin.user_id,
                "generated_password": raw_password
            }

    @router.put("/superadmins/{superadmin_id}/toggle-active")
    def toggle_superadmin_active(
        superadmin_id: int,
        current_userid: int,
        db: Session = Depends(get_db)
    ):
        current_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        _ensure_superadmin(current_user)

        superadmin = db.query(ausUser).filter(ausUser.user_id == superadmin_id, func.lower(ausUser.role) == "superadmin").first()
        if not superadmin:
            raise HTTPException(status_code=404, detail="SuperAdmin not found")

        superadmin.active = 1 if superadmin.active == 0 else 0

        db.commit()

        # Log the superadmin activation/deactivation activity
        action = "activated" if superadmin.active else "deactivated"
        log_activity(
            db=db,
            log_details=f"SuperAdmin '{superadmin.name}' {action} by {current_user.name}",
            user_action=f"SuperAdmin {action.capitalize()}",
            current_user=current_user,
            user_id=superadmin.user_id,
            user_email=superadmin.email,
            user_name=superadmin.name,
            user_role="superadmin"
        )

        return {"message": f"SuperAdmin {action}", "active": superadmin.active}

    @router.delete("/superadmins/{superadmin_id}")
    def delete_superadmin(
        superadmin_id: int,
        current_userid: int,
        db: Session = Depends(get_db)
    ):
        current_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        _ensure_superadmin(current_user)

        if superadmin_id == current_user.user_id:
            raise HTTPException(status_code=403, detail="You cannot delete your own account.")

        superadmin = db.query(ausUser).filter(ausUser.user_id == superadmin_id, func.lower(ausUser.role) == "superadmin").first()
        if not superadmin:
            raise HTTPException(status_code=404, detail="SuperAdmin not found")

        # Log the superadmin deletion activity before deleting
        log_activity(
            db=db,
            log_details=f"SuperAdmin '{superadmin.name}' deleted by {current_user.name}",
            user_action="SuperAdmin Deleted",
            current_user=current_user,
            user_id=superadmin.user_id,
            user_email=superadmin.email,
            user_name=superadmin.name,
            user_role="superadmin"
        )

        db.delete(superadmin)
        db.commit()
        return {"message": "SuperAdmin deleted successfully"}


    @router.get("/companies")
    def list_companies(current_userid: int, db: Session = Depends(get_db)):
        current_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not current_user:
            raise HTTPException(status_code=404, detail="User not found")
        
        _ensure_superadmin(current_user)

        companies = db.query(Company).all()
        return {"companies": companies}
    
    # Add this Pydantic model for the combined payload
    class CompanyWithAdminCreate(BaseModel):
        company_name: str
        company_type: Optional[str] = None
        description: Optional[str] = None
        email: str
        name: str



    @router.post("/companies-with-admin")
    def add_company_with_admin(
        payload: CompanyWithAdminCreate, 
        current_userid: int, 
        db: Session = Depends(get_db)
    ):
        try:
            # Fetch the current logged-in user's details from aus_users table
            current_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
            if not current_user:
                raise HTTPException(status_code=404, detail="User not found")
            
            # Check if current user is superadmin (from code 1)
            _ensure_superadmin(current_user)

            # Step 1: Create the new company
            new_company = Company(
                company_name=payload.company_name,
                company_type=payload.company_type,
                description=payload.description,
                active=True
            )

            db.add(new_company)
            db.commit()
            db.refresh(new_company)

            # Step 2: Copy parameters from c_parameter table to parameter table for the new company
            copied_parameters_count = 0
            try:
                # Get all records from c_parameter table
                c_parameters = db.query(CParameter).all()
                
                if c_parameters:
                    copied_count = 0
                    skipped_count = 0
                    
                    # Copy each record to parameter table
                    for c_param in c_parameters:
                        # Skip records with null param_type or param_value
                        if not c_param.param_type or not c_param.param_value:
                            skipped_count += 1
                            continue
                            
                        # Check if this parameter already exists for this company to avoid duplicates
                        existing_param = db.query(Parameter).filter(
                            Parameter.param_type == c_param.param_type,
                            Parameter.param_value == c_param.param_value,
                            Parameter.fk_company_id == new_company.company_id
                        ).first()
                        
                        if not existing_param:
                            # Create new parameter record
                            new_parameter = Parameter(
                                param_type=c_param.param_type,
                                param_value=c_param.param_value,
                                fk_company_id=new_company.company_id
                            )
                            db.add(new_parameter)
                            copied_count += 1
                        else:
                            skipped_count += 1
                    
                    db.commit()
                    copied_parameters_count = copied_count
                    
                    # Log parameter copy activity
                    log_activity(
                        db=db,
                        log_details=f"Copied {copied_count} parameters to new company '{new_company.company_name}' (ID: {new_company.company_id}). Skipped {skipped_count} duplicates/invalid records.",
                        user_action="Parameters Copied",
                        current_user=current_user
                    )
                    
            except Exception as param_error:
                # Log the error but don't stop the company creation process
                error_log = ErrorLog(
                    error_code="500",
                    api_name="copy_parameter_in_company_creation",
                    page_name="company_creation",
                    desc_apierror=f"Error copying parameters for new company {new_company.company_id}: {str(param_error)}",
                    fk_company_id=new_company.company_id
                )
                db.add(error_log)
                db.commit()

            # Step 3: Create the admin user for this company
            user_type = "admin"  # Default role for company admin
            accesses = "read,write"  # Since role is admin

            # Generate password
            raw_password = generate_password()
            hashed_password = hash_password(raw_password)

            # Create new user record with the newly created company ID
            new_user = ausUser(
                email=payload.email,
                name=payload.name,
                role=user_type.lower(),
                user_type=user_type.lower(),
                accesses=accesses,
                password_hash=hashed_password,
                profile_img=None,
                fk_company_id=new_company.company_id,  # Use the newly created company ID
            )

            db.add(new_user)
            db.commit()
            db.refresh(new_user)

            # Log the company creation activity
            log_activity(
                db=db,
                log_details=f"Company '{new_company.company_name}' created with admin user '{new_user.name}' by {current_user.name}. Parameters copied: {copied_parameters_count}",
                user_action="Company Added with Admin",
                current_user=current_user
            )

            # Create additional log entry for user creation
            log_details = f"{current_user.name} has added new admin user {new_user.name} for company {new_company.company_name}. Copied {copied_parameters_count} parameters."

            new_log = Log(
                user_id=new_user.user_id,
                user_email=current_user.email,
                user_name=current_user.name,
                user_role=current_user.role,
                user_action="New admin user added with company",
                current_userid=current_user.user_id,
                log_details=log_details,
            )

            db.add(new_log)
            db.commit()

            # Prepare and send email notification to the new admin user
            email_subject = "Your Company Account Has Been Created"
            email_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Company Account Created</title>
    </head>
    <body style="font-family: Arial, sans-serif; background-color: #f3f3f3; padding: 20px;">
        <div style="max-width: 600px; margin: auto; background-color: #ffffff; padding: 20px; border-radius: 8px; text-align: center;">
            <div style="background-color: #222F3A; padding: 20px; border-top-left-radius: 8px; border-top-right-radius: 8px; text-align: center;">
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                    <tr>
                        <td align="center">
                            <img src="cid:aussizzlogo" alt="Code4X Marketing" style="height: 40px; vertical-align: middle;">
                            <span style="color: #ffffff; font-size: 24px; font-weight: bold; vertical-align: middle; margin-left: 10px;">Code4X Marketing</span>
                        </td>
                    </tr>
                </table>
            </div>
            <div style="padding: 20px; text-align: left; color: #000000;">
                <h2 style="color: #000000;">Your Company Account Has Been Created</h2>
                <p style="color: #000000;">Hello <strong>{payload.name}</strong>,</p>
                <p style="color: #000000;">Your company <strong>{payload.company_name}</strong> has been registered and your admin account has been successfully created.</p>
                <p style="color: #000000;">Here are your login credentials:</p>
                <p style="color: #000000;"><strong>Username:</strong> <a href="mailto:{payload.email}">{payload.email}</a></p>
                <p><strong>Password:</strong> <span style="background-color: #f3f3f3; padding: 10px; border-radius: 5px; font-weight: bold;">{raw_password}</span></p>
                <p style="color: #000000;"><strong>Company:</strong> {payload.company_name}</p>
                <p style="color: #000000;"><strong>Your Role:</strong> Administrator</p>
                <p>Please keep your credentials secure and change your password after first login.</p>
            </div>
            <div style="padding: 20px; font-size: 14px; color: #000000;">
                <p>Regards,</p>
                <p style="color: #000000;"><strong>Code4X Marketing Team</strong></p>
            </div>
        </div>
    </body>
    </html>
            """

            # Send the email
            email_response = send_email(payload.email, email_subject, email_body, db)

            # Prepare response with both company and user details
            response_data = {
                "company": {
                    "company_id": new_company.company_id,
                    "company_name": new_company.company_name,
                    "company_type": new_company.company_type,
                    "description": new_company.description,
                    "active": new_company.active
                },
                "admin_user": {
                    "user_id": new_user.user_id,
                    "email": new_user.email,
                    "name": new_user.name,
                    "role": new_user.role,
                    "user_type": new_user.user_type,
                    "fk_company_id": new_user.fk_company_id
                },
                "parameters_copied": copied_parameters_count,
                "generated_password": raw_password,
                "email_sent": email_response
            }

            return response_data

        except Exception as e:
            db.rollback()
            raise HTTPException(status_code=500, detail=f"Error creating company with admin: {str(e)}")



    

    @router.put("/companies/{company_id}/toggle-active")
    def toggle_company_active(company_id: int, current_userid: int, db: Session = Depends(get_db)):
        current_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not current_user:
            raise HTTPException(status_code=404, detail="User not found")
        
        _ensure_superadmin(current_user)

        company = db.query(Company).filter(Company.company_id == company_id).first()
        if not company:
            raise HTTPException(status_code=404, detail="Company not found")

        company.active = not company.active
        db.commit()
        db.refresh(company)

        # Log the company activation/deactivation activity
        action = "activated" if company.active else "deactivated"
        log_activity(
            db=db,
            log_details=f"Company '{company.company_name}' {action} by {current_user.name}",
            user_action=f"Company {action.capitalize()}",
            current_user=current_user
        )

        return {"message": f"Company {action}", "active": company.active}

    @router.put("/companies/{company_id}/description")
    def update_company_description(
        company_id: int,
        body: CompanyDescriptionUpdate,
        current_userid: int,
        db: Session = Depends(get_db)
    ):
        current_user = db.query(ausUser).filter(ausUser.user_id == current_userid).first()
        if not current_user:
            raise HTTPException(status_code=404, detail="User not found")

        _ensure_superadmin(current_user)

        company = db.query(Company).filter(Company.company_id == company_id).first()
        if not company:
            raise HTTPException(status_code=404, detail="Company not found")

        # Truncate description to 255 chars to respect DB constraint
        company.description = (body.description or None)
        if company.description and len(company.description) > 255:
            company.description = company.description[:255]

        db.commit()
        db.refresh(company)
        return {"message": "Company description updated", "description": company.description}

    @router.delete("/companies/{company_id}")
    def delete_company(
        company_id: int,
        current_userid: int,
        db: Session = Depends(get_db)
    ):
        # 1️⃣ Validate user
        current_user = (
            db.query(ausUser)
            .filter(ausUser.user_id == current_userid)
            .first()
        )
        if not current_user:
            raise HTTPException(status_code=404, detail="User not found")

        _ensure_superadmin(current_user)

        # 2️⃣ Fetch company
        company = (
            db.query(Company)
            .filter(Company.company_id == company_id)
            .first()
        )
        if not company:
            raise HTTPException(status_code=404, detail="Company not found")

        # 3️⃣ COPY company data → delete_companies table
        deleted_company = DeleteCompany(
            company_id=company.company_id,
            company_name=company.company_name,
            company_type=company.company_type,
            description=company.description,
            active=company.active,
            date_created=company.date_created,
            date_last_updated=company.date_last_updated,
            input_text_token=company.input_text_token,
            output_text_token=company.output_text_token,
            input_img_token=company.input_img_token,
            output_img_token=company.output_img_token,
        )

        db.add(deleted_company)

        # 4️⃣ Log activity (optional but recommended)
        log_activity(
            db=db,
            log_details=f"Company '{company.company_name}' archived and deleted by {current_user.name}",
            user_action="Company Deleted (Archived)",
            current_user=current_user,
        )

        # 5️⃣ Delete ONLY the company row
        db.delete(company)

        # 6️⃣ Commit everything together
        db.commit()

        return {
            "message": "Company deleted successfully and archived",
            "archived_company_id": deleted_company.deleted_company_id,
        }


    return router