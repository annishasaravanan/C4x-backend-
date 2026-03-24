from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    TIMESTAMP,
    ForeignKey,
    func,
    Date,
    JSON,
    Float,
    DECIMAL,
    BigInteger,
)

from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime, date
import pytz
from typing import Optional
from sqlalchemy.dialects.postgresql import JSONB, ARRAY  # ✅ Add this line
from typing import List, Optional, Dict, Any
from sqlalchemy.dialects.postgresql import INET

from sqlalchemy import DateTime


Base = declarative_base()


def get_ist_time():
    """Get current time in IST timezone"""
    ist = pytz.timezone("Asia/Kolkata")
    return datetime.now(ist)


# User Management Models
class ausUser(Base):
    __tablename__ = "aus_users"

    user_id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    role = Column(String(100), nullable=False)
    user_type = Column(String(100), nullable=False)
    accesses = Column(String(255), nullable=False)
    password_hash = Column(Text, nullable=False)
    date_created = Column(TIMESTAMP, server_default=func.current_timestamp())
    date_last_updated = Column(TIMESTAMP,server_default=func.current_timestamp(),onupdate=func.current_timestamp(),)
    manager_id = Column(Integer, ForeignKey("aus_users.user_id"), nullable=True)
    active = Column(Integer, nullable=False, server_default="1")
    profile_img = Column(String(255), nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    time_zone = Column(Text, nullable=True)
    negative_comments = Column(Boolean, nullable=False, default=False)
    device_id = Column(Text, nullable=True)
    device_opt = Column(Text, nullable=True)
    weekly_post_analysis = Column(Boolean, nullable=True, default=False)



# Company Management Models
class Company(Base):
    __tablename__ = "companies"

    company_id = Column(Integer, primary_key=True, index=True)
    company_name = Column(String(255), nullable=False)
    company_type = Column(String(100), nullable=True)
    description = Column(String(255), nullable=True)
    active = Column(Boolean, nullable=False, server_default="t")
    date_created = Column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())
    date_last_updated = Column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())
    input_text_token = Column(JSONB, nullable=True)
    output_text_token = Column(JSONB, nullable=True)
    input_img_token = Column(JSONB, nullable=True)
    output_img_token = Column(JSONB, nullable=True)
    posts_generated = Column(BigInteger, nullable=False, server_default="0")
    images_generated = Column(BigInteger, nullable=False, server_default="0")
    number_of_users = Column(BigInteger, nullable=False, server_default="0")
    number_of_brands = Column(BigInteger, nullable=False, server_default="0")


# Logging Models
class Log(Base):
    __tablename__ = "logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    date = Column(TIMESTAMP, default=get_ist_time)
    log_details = Column(Text, nullable=True)
    post_id = Column(Integer, ForeignKey("posts.postid"), nullable=True)
    event_id = Column(Integer, nullable=True)
    user_id = Column(Integer, nullable=True)
    user_email = Column(String(100), nullable=True)
    user_name = Column(String(100), nullable=True)
    user_role = Column(String(50), nullable=True)
    user_action = Column(String(100), nullable=True)
    current_userid = Column(Integer, nullable=True)
    para_id = Column(Integer, nullable=True)
    template_id = Column(Integer, nullable=True)
    template_posts_id = Column(Integer, nullable=True)
    api_cred = Column(String(255), nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    brand_id = Column(Integer, nullable=True)
    product_id = Column(Integer, nullable=True)
    campaign_id = Column(Integer, nullable=True)
    campaign_post_id = Column(Integer, nullable=True)


class ErrorLog(Base):
    __tablename__ = "error_logs"

    id = Column(Integer, primary_key=True, index=True)
    error_code = Column(String, nullable=True)
    api_name = Column(String, nullable=True)
    page_name = Column(Text, nullable=True)
    current_date_time = Column(TIMESTAMP, server_default=func.now())
    desc_apierror = Column(Text, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


# Post Management Models
class Post(Base):
    __tablename__ = "posts"

    postid = Column(Integer, primary_key=True, index=True, autoincrement=True)
    post_schedule_date_time = Column(TIMESTAMP, nullable=True, default=get_ist_time)
    post_posted_date_time = Column(TIMESTAMP, nullable=True, default=get_ist_time)
    post_img_url = Column(Text, nullable=True)
    post_goal = Column(Text, nullable=False)
    posting_platform = Column(String(100), nullable=False)
    tonality = Column(String(255), nullable=True)
    target_audience = Column(Text, nullable=True)
    post_content = Column(Text, nullable=False)
    post_status = Column(Text, nullable=False)
    newsid = Column(Integer, nullable=True)
    generated_hashtags = Column(Text, nullable=True)
    posted_by = Column(String(100), nullable=True)
    schedule_by = Column(String(100), nullable=True)
    post_title = Column(String(255), nullable=True)
    eventid = Column(Integer, nullable=True)
    posted = Column(Boolean, default=False)
    #     # New fields
    post_title = Column(String(255), nullable=True)  # New title field
    post_source = Column(String(255), nullable=True)  # New source field
    post_instructions = Column(Text, nullable=True)  # New instructions field
    time_zone = Column(String(255), nullable=True)  # New time_zone field
    eventid = Column(Integer, nullable=True)  # New eventid field
    posted = Column(Boolean, default=False)  # New posted field
    chatgpt_model = Column(String(255), nullable=True)  # New chatgpt_model field
    image_url = Column(Text, nullable=True)
    posting_for = Column(Text, nullable=True)
    ideaid = Column(String(255), nullable=True)  # New field for idea ID
    hooksid = Column(String(255), nullable=True)  # New field for idea ID
    brandid = Column(String(255), nullable=True)
    # Facebook fields
    facebook_image_url = Column(Text, nullable=True)
    facebook_image_upload = Column(Text, nullable=True)
    facebook_video_url = Column(Text, nullable=True)

    # Instagram fields
    insta_image_url = Column(Text, nullable=True)
    insta_image_upload = Column(Text, nullable=True)
    insta_video_url = Column(Text, nullable=True)

    # LinkedIn fields
    linkedin_image_url = Column(Text, nullable=True)
    linkedin_image_upload = Column(Text, nullable=True)
    linkedin_video_url = Column(Text, nullable=True)
    linkedin_docs = Column(Text, nullable=True)

    # Twitter fields
    twitter_image_url = Column(Text, nullable=True)
    twitter_image_upload = Column(Text, nullable=True)
    twitter_video_url = Column(Text, nullable=True)

    # Platform content fields
    facebook_content = Column(Text, nullable=True)
    twitter_content = Column(Text, nullable=True)
    insta_content = Column(Text, nullable=True)
    linkedin_content = Column(Text, nullable=True)
    api_group_ids = Column(Text, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)

    facebookSequenceImage = Column(Text, nullable=True)
    instagramSequenceImage = Column(Text, nullable=True)
    twitterSequenceImage = Column(Text, nullable=True)
    linkedinSequenceImage = Column(Text, nullable=True)

    facebookPostType = Column(String(100), nullable=True)
    instagramPostType = Column(String(100), nullable=True)
    twitterPostType = Column(String(100), nullable=True)
    linkedinPostType = Column(String(100), nullable=True)

    linkedin_caption = Column(Text, nullable=True)
    facebook_caption = Column(Text, nullable=True)
    instagram_caption = Column(Text, nullable=True)
    twitter_caption = Column(Text, nullable=True)

    selectedCaption = Column(Text, nullable=True)  # General/Facebook caption
    selectedInstagramCaption = Column(Text, nullable=True)
    selectedTwitterCaption = Column(Text, nullable=True)
    selectedLinkedinCaption = Column(Text, nullable=True)

    selectFacebookHashTags= Column(Text, nullable=True)
    selectInstagramHashTags= Column(Text, nullable=True)
    selectTwitterHashTags= Column(Text, nullable=True)
    selectLinkedinHashTags= Column(Text, nullable=True)

    facebook_video_upload = Column(Text, nullable=True)
    instagram_video_upload = Column(Text, nullable=True)
    twitter_video_upload = Column(Text, nullable=True)
    linkedin_video_upload = Column(Text, nullable=True)

    facebookImageInstruction = Column(Text, nullable=True)
    instagramImageInstruction = Column(Text, nullable=True)
    twitterImageInstruction = Column(Text, nullable=True)
    linkedinImageInstruction = Column(Text, nullable=True)

    campaign_id = Column(Integer, nullable=True)
    facebook_history = Column(JSONB, nullable=True)
    instagram_history = Column(JSONB, nullable=True)
    twitter_history = Column(JSONB, nullable=True)
    linkedin_history = Column(JSONB, nullable=True)
    facebook_img_history = Column(JSONB, nullable=True)
    instagram_img_history = Column(JSONB, nullable=True)
    twitter_img_history = Column(JSONB, nullable=True)
    linkedin_img_history = Column(JSONB, nullable=True)
    facebook_hashtags = Column(Text, nullable=True)
    instagram_hashtags = Column(Text, nullable=True)
    twitter_hashtags = Column(Text, nullable=True)
    linkedin_hashtags = Column(Text, nullable=True)
    facebookPostId = Column(Text, nullable=True)
    instagramPostId = Column(Text, nullable=True)
    twitterPostId = Column(Text, nullable=True)
    linkedinPostId = Column(Text, nullable=True)



# Event Management Models
class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    date = Column(TIMESTAMP, nullable=True)
    description = Column(Text, nullable=True)
    post_generated = Column(Text, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


# News Management Models
class NewsItem(Base):
    __tablename__ = "news_items"

    newsid = Column(Integer, primary_key=True, index=True)
    newspull_date = Column(Date, default=date.today)
    article_title = Column(Text, nullable=True)
    article_content = Column(Text, nullable=True)
    article_url = Column(Text, nullable=True)
    article_image = Column(Text, nullable=True)
    article_posted_date = Column(TIMESTAMP, default=get_ist_time)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


# Parameter Management Models
class Parameter(Base):
    __tablename__ = "parameter"

    paraid = Column(Integer, primary_key=True, index=True)
    param_type = Column(String(100), nullable=False)
    param_value = Column(Text, nullable=False)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


# Template Management Models
class Template(Base):
    __tablename__ = "template"

    template_id = Column(Integer, primary_key=True, index=True)
    template_title = Column(String(255), nullable=False)
    template_content = Column(Text, nullable=True)
    template_params = Column(Text, nullable=True)
    created_date = Column(TIMESTAMP, server_default=func.now())
    added_by = Column(Integer, nullable=False)
    chatgpt_model = Column(String(255), nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class TemplatePosts(Base):
    __tablename__ = "template_posts"

    # template_posts_id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, primary_key=True, nullable=True)
    # template_id = Column(Integer, ForeignKey("templates.template_id"), nullable=True)
    # template_title = Column(String(255), nullable=False)
    # template_content = Column(Text, nullable=False)
    # chatgpt_model = Column(String(100), nullable=True)
    # scheduled_date_time = Column(TIMESTAMP, nullable=True)
    # time_zone = Column(String(100), nullable=True)
    # status = Column(String(100), nullable=True)
    # template_platform = Column(String(100), nullable=True)
    # template_img = Column(String(255), nullable=True)
    # image_url = Column(Text, nullable=True)
    # posting_for = Column(String(100), nullable=True)
    # facebook_image_url = Column(Text, nullable=True)
    # facebook_image_upload = Column(String(255), nullable=True)
    # facebook_video_url = Column(Text, nullable=True)
    # insta_image_url = Column(Text, nullable=True)
    # insta_image_upload = Column(String(255), nullable=True)
    # insta_video_url = Column(Text, nullable=True)
    # linkedin_image_url = Column(Text, nullable=True)
    # linkedin_image_upload = Column(String(255), nullable=True)
    # linkedin_video_url = Column(Text, nullable=True)
    # twitter_image_url = Column(Text, nullable=True)
    # twitter_image_upload = Column(String(255), nullable=True)
    # twitter_video_url = Column(Text, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    # created_date = Column(TIMESTAMP, default=get_ist_time)
    # updated_date = Column(TIMESTAMP, default=get_ist_time, onupdate=get_ist_time)
    # template_id = Column(Integer, primary_key=True, autoincrement=True)
    template_title = Column(Text, nullable=False)
    template_content = Column(Text, nullable=False)
    template_img = Column(Text, nullable=True)
    created = Column(TIMESTAMP, server_default=func.now())
    chatgpt_model = Column(Text(255), nullable=True)
    scheduled_date_time = Column(TIMESTAMP, nullable=True)
    time_zone = Column(Text(255), nullable=True)
    status = Column(Text(255), nullable=False)
    posted = Column(Boolean, server_default="false")
    template_platform = Column(Text(255), nullable=True)
    image_url = Column(Text, nullable=True)
    posting_for = Column(Text, nullable=True)
    # Facebook fields
    facebook_image_url = Column(Text, nullable=True)
    facebook_image_upload = Column(Text, nullable=True)
    facebook_video_url = Column(Text, nullable=True)

    # Instagram fields
    insta_image_url = Column(Text, nullable=True)
    insta_image_upload = Column(Text, nullable=True)
    insta_video_url = Column(Text, nullable=True)

    # LinkedIn fields
    linkedin_image_url = Column(Text, nullable=True)
    linkedin_image_upload = Column(Text, nullable=True)
    linkedin_video_url = Column(Text, nullable=True)
    linkedin_docs = Column(Text, nullable=True)

    # Twitter fields
    twitter_image_url = Column(Text, nullable=True)
    twitter_image_upload = Column(Text, nullable=True)
    twitter_video_url = Column(Text, nullable=True)

    # Platform content fields
    facebook_content = Column(Text, nullable=True)
    twitter_content = Column(Text, nullable=True)
    insta_content = Column(Text, nullable=True)
    linkedin_content = Column(Text, nullable=True)
    api_group_ids = Column(Text, nullable=True)


# API Credential Management Models
# class APICred(Base):
#     __tablename__ = "api_cred"

#     id = Column(Integer, primary_key=True, index=True)
#     parameter = Column(String(255), unique=True, nullable=False)
#     param_value = Column(Text, nullable=False)
#     created_date = Column(TIMESTAMP, default=get_ist_time)
#     updated_date = Column(TIMESTAMP, default=get_ist_time, onupdate=get_ist_time)


class APICred(Base):
    __tablename__ = "api_cred"

    parameter_id = Column(Integer, primary_key=True, index=True)
    parameter = Column(String(255), unique=True, nullable=False)
    param_value = Column(Text, nullable=False)
    related_id = Column(Integer)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"))


class ApiManage(Base):
    __tablename__ = "api_manage"

    api_manage_id = Column(Integer, primary_key=True, autoincrement=True)
    account_name = Column(String(255))
    account_type = Column(String(255))
    insagram_page_id = Column(Text)
    instagram_access_token = Column(Text)
    facebook_page_id = Column(Text)
    facebook_access_token = Column(Text)
    linkedin_page_id = Column(Text)
    linkedin_access_token = Column(Text)
    twitter_customer_key = Column(Text)
    twitter_customer_secret = Column(Text)
    twitter_access_token = Column(Text)
    twitter_access_secret = Column(Text)
    platform = Column(String(255))  # added field
    account_link = Column(Text)
    status = Column(String(255))
    tokenstatus = Column(String(255))
    tokenvalidity = Column(DateTime)#timeStamp

    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class ApiGroup(Base):
    __tablename__ = "api_groups"

    api_groups_id = Column(Integer, primary_key=True, index=True)
    group_name = Column(String(255), nullable=False)
    api_manage_id = Column(Text, nullable=True)
    profile_link = Column(Text, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    # created_date = Column(TIMESTAMP, default=get_ist_time)
    # updated_date = Column(TIMESTAMP, default=get_ist_time, onupdate=get_ist_time)


# Keyword and Analysis Models
class Keyword(Base):
    __tablename__ = "keywords"

    key_id = Column(Integer, primary_key=True, index=True)
    keyword = Column(String(255), nullable=False)
    result = Column(JSON, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    # created_date = Column(TIMESTAMP, default=get_ist_time)


class KeywordsQuestion(Base):
    __tablename__ = "keywords_question"

    key_id = Column(Integer, primary_key=True, index=True)
    keyword_question = Column(Text, nullable=True)
    code = Column(Text, nullable=False)
    result = Column(JSON, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class Hook(Base):
    __tablename__ = "hooks"

    id = Column(Integer, primary_key=True, index=True)
    keyword = Column(Text, nullable=True)
    count = Column(Integer, nullable=True)
    result = Column(JSON(100), nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    # created_date = Column(TIMESTAMP, default=get_ist_time)


class WebsiteHook(Base):
    __tablename__ = "website_hooks"

    id = Column(Integer, primary_key=True, index=True)
    website = Column(String, nullable=False)
    result = Column(JSON(100), nullable=True)  # store dict of categories → hooks
    count = Column(Integer, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class WebsiteIdea(Base):
    __tablename__ = "website_idea"

    id = Column(Integer, primary_key=True, index=True)
    website = Column(String, nullable=False)
    result = Column(JSON(100), nullable=True)  # store dict of categories → hooks
    count = Column(Integer, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class Idea(Base):
    __tablename__ = "ideas"

    id = Column(Integer, primary_key=True, index=True)
    keyword = Column(Text, nullable=True)
    count = Column(Integer, default=0)
    result = Column(JSON, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    # created_date = Colu/mn(TIMESTAMP, default=get_ist_time)


# Analysis Models
class PostAnalysis(Base):
    __tablename__ = "postanalysis"

    id = Column(Integer, primary_key=True, index=True)
    platform = Column(Text, nullable=True)
    page_id = Column(Text, nullable=True)
    data = Column(JSON, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class RelatedKeywordModel(Base):
    __tablename__ = "related_keywords"

    id = Column(Integer, primary_key=True, index=True)
    hook_id = Column(Integer, nullable=False)
    result = Column(JSON, nullable=False)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class IdeaModel(Base):
    __tablename__ = "ideas_related"

    id = Column(Integer, primary_key=True, index=True)
    hook_id = Column(Integer, nullable=False)
    result = Column(JSON, nullable=False)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class SocialMediaAnalysis(Base):
    __tablename__ = "social_media_analysis"

    id = Column(Integer, primary_key=True, index=True)
    platform = Column(String(100), nullable=False)
    username = Column(String(255), nullable=False)
    # result = Column(Text, nullable=True)
    result = Column(JSONB)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    # created_date = Column(TIMESTAMP, default=get_ist_time)
    # updated_date = Column(TIMESTAMP, default=get_ist_time, onupdate=get_ist_time)


# Brand Management Models
class Brand(Base):
    __tablename__ = "brands"

    brand_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    b_name = Column(String(255), nullable=True)
    detaile_brand = Column(Text, nullable=True)
    b_date = Column(Date, server_default=func.current_date())
    general_guidelines = Column(Text, nullable=True)
    instagram_prompt = Column(Text, nullable=True)
    facebook_prompt = Column(Text, nullable=True)
    twitter_prompt = Column(Text, nullable=True)
    linkedin_prompt = Column(Text, nullable=True)
    instagram_instructions = Column(Text, nullable=True)
    facebook_instruction = Column(Text, nullable=True)
    linkedin_instruction = Column(Text, nullable=True)
    twitter_instruction = Column(Text, nullable=True)
    user_id = Column(Integer, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    facebook_img_prompt = Column(Text, nullable=True)
    instagram_img_prompt = Column(Text, nullable=True)
    twitter_img_prompt = Column(Text, nullable=True)
    linkedin_img_prompt = Column(Text, nullable=True)
    facebookimagecheckbox = Column(Boolean, default=False, nullable=False)
    instagramimagecheckbox = Column(Boolean, default=False, nullable=False)
    twitterimagecheckbox = Column(Boolean, default=False, nullable=False)
    linkedinimagecheckbox = Column(Boolean, default=False, nullable=False)
    brand_url = Column(Text, nullable=True)
    b_facebook_img = Column(Text, nullable=True)
    b_insta_img = Column(Text, nullable=True)
    b_linkedin_img = Column(Text, nullable=True)
    b_twitter_img = Column(Text, nullable=True)
    # new files form here
    brand_g_name = Column(Text, nullable=True)
    brand_g_slogan = Column(Text, nullable=True)
    brand_g_description = Column(Text, nullable=True)
    brand_g_mission_statement = Column(Text, nullable=True)
    brand_g_target_audience = Column(Text, nullable=True)
    brand_p_colors = Column(Text, nullable=True)
    brand_s_colors = Column(Text, nullable=True)
    brand_logo_upload = Column(Text, nullable=True)
    brand_font_style = Column(Text, nullable=True)
    brand_image_style = Column(Text, nullable=True)
    brand_do_dont = Column(Text, nullable=True)

    brand_voice = Column(Text, nullable=True)
    brand_writing_style = Column(Text, nullable=True)
    brand_personality_traits = Column(Text, nullable=True)
    brand_v_keywords = Column(Text, nullable=True)
    brand_avoid_words = Column(Text, nullable=True)
    brand_content_type = Column(Text, nullable=True)
    brand_hashtages = Column(Text, nullable=True)

    brand_cta_style = Column(Text, nullable=True)
    brand_emoji = Column(Boolean, default=False, nullable=False)
    brand_img_text_r = Column(Float, default=0.0, nullable=False)
    brand_ploatfrom_f = Column(Text, nullable=True)
    brand_img_ratio = Column(Text, nullable=True)
    brand_logo_place = Column(Text, nullable=True)
    brand_hash_prefix = Column(Text, nullable=True)

    cta_style = Column(Text, nullable=True)
    facebook_img_guide = Column(Text, nullable=True)
    instagram_img_guide = Column(Text, nullable=True)
    twitter_img_guide = Column(Text, nullable=True)
    linkedin_img_guide = Column(Text, nullable=True)
    brand_identity_version = Column(JSONB, nullable=True)
    assigned_users = Column(Text, nullable=True)




class BProduct(Base):
    __tablename__ = "b_products"

    product_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    brand_id = Column(Integer, nullable=False)
    p_name = Column(String(255), nullable=True)
    p_services = Column(String(255), nullable=True)
    p_detailes = Column(Text, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    p_url = Column(Text, nullable=True)


# Pydantic Models for Brand Operations

from pydantic import BaseModel


# --- Campaign Management Models ---
class Campaign(Base):
    __tablename__ = "campaigns"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    brand_id = Column(Integer, nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    goal = Column(Text, nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    status = Column(String(50), nullable=False, default="active")
    date_created = Column(TIMESTAMP, server_default=func.now())
    date_last_updated = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())
    tonality = Column(String(255), nullable=True)
    target_audience = Column(Text, nullable=True)
    # post_source = Column(String(255), nullable=True)
    post_goal = Column(Text, nullable=True)
    timezone = Column(Text, nullable=True)
    platforms = Column(Text, nullable=True)
    chatgpt_model = Column(Text, nullable=True)
    content_status = Column(Text, nullable=True)

    api_group_ids = Column(Text, nullable=True)
    update_posts = Column(Text, nullable=False, server_default="false")
    fk_company_id = Column(Integer, nullable=True)

    posts = relationship("CampaignPost", back_populates="campaign", cascade="all, delete-orphan")
    analytics = relationship("CampaignAnalytics", back_populates="campaign", uselist=False)
    no_of_posts = Column(Integer, nullable=True)
    no_of_images = Column(Integer, nullable=True)


class CampaignPost(Base):
    __tablename__ = "campaign_posts"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=False)
    channel = Column(String(100), nullable=True)
    post_type = Column(String(100), nullable=True)
    theme = Column(String(100), nullable=True)
    content_ref = Column(String(100), nullable=True)
    scheduled_date = Column(Date, nullable=True)
    # status = Column(Text, nullable=True)
    title = Column(String(225), nullable=True)
    schedule_time = Column(Text, nullable=True)
    post_instructions = Column(Text, nullable=True)  # New instructions field
    post_source = Column(String(255), nullable=True)  # New source field
    brand_id = Column(Integer, nullable=False)
    goal = Column(Text, nullable=False)
    tonality = Column(String(255), nullable=True)
    target_audience = Column(Text, nullable=True)
    # post_source = Column(String(255), nullable=True)
    post_goal = Column(Text, nullable=True)
    timezone = Column(Text, nullable=True)
    platforms = Column(Text, nullable=True)
    chatgpt_model = Column(Text, nullable=True)
    api_group_ids = Column(Text, nullable=True)

    facebook_content = Column(Text, nullable=True)
    twitter_content = Column(Text, nullable=True)
    insta_content = Column(Text, nullable=True)
    linkedin_content = Column(Text, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)
    facebook_caption = Column(Text, nullable=True)
    instagram_caption = Column(Text, nullable=True)
    twitter_caption = Column(Text, nullable=True)
    linkedin_caption = Column(Text, nullable=True)

    selectedCaption = Column(Text, nullable=True)  # General/Facebook caption
    selectedInstagramCaption = Column(Text, nullable=True)
    selectedTwitterCaption = Column(Text, nullable=True)
    selectedLinkedinCaption = Column(Text, nullable=True)

    selectFacebookHashTags= Column(Text, nullable=True)
    selectInstagramHashTags= Column(Text, nullable=True)
    selectTwitterHashTags= Column(Text, nullable=True)
    selectLinkedinHashTags= Column(Text, nullable=True)


    # Facebook fields
    facebook_image_url = Column(Text, nullable=True)
    facebook_image_upload = Column(Text, nullable=True)
    facebook_video_url = Column(Text, nullable=True)

    # Instagram fields
    insta_image_url = Column(Text, nullable=True)
    insta_image_upload = Column(Text, nullable=True)
    insta_video_url = Column(Text, nullable=True)

    # LinkedIn fields
    linkedin_image_url = Column(Text, nullable=True)
    linkedin_image_upload = Column(Text, nullable=True)
    linkedin_video_url = Column(Text, nullable=True)
    linkedin_docs = Column(Text, nullable=True)

    # Twitter fields
    twitter_image_url = Column(Text, nullable=True)
    twitter_image_upload = Column(Text, nullable=True)
    twitter_video_url = Column(Text, nullable=True)

    facebookSequenceImage = Column(Text, nullable=True)
    instagramSequenceImage = Column(Text, nullable=True)
    twitterSequenceImage = Column(Text, nullable=True)
    linkedinSequenceImage = Column(Text, nullable=True)

    facebookPostType = Column(String(100), nullable=True)
    instagramPostType = Column(String(100), nullable=True)
    twitterPostType = Column(String(100), nullable=True)
    linkedinPostType = Column(String(100), nullable=True)
    postid = Column(Integer, nullable=True)
    post_status = Column(Text, nullable=True)
    eventid = Column(Integer, nullable=True)
    posting_platform = Column(String(100), nullable=True)  # <-- NEW
    post_content = Column(Text, nullable=True)
    post_title = Column(String(225), nullable=True)
    facebookPostId = Column(Text, nullable=True)
    instagramPostId = Column(Text, nullable=True)
    linkedinPostId = Column(Text, nullable=True)
    twitterPostId = Column(Text, nullable=True)
    posting_for = Column(Text, nullable=True)


    facebook_video_upload = Column(Text, nullable=True)
    instagram_video_upload = Column(Text, nullable=True)
    twitter_video_upload = Column(Text, nullable=True)
    linkedin_video_upload = Column(Text, nullable=True)

    facebookImageInstruction = Column(Text, nullable=True)
    instagramImageInstruction = Column(Text, nullable=True)
    twitterImageInstruction = Column(Text, nullable=True)
    linkedinImageInstruction = Column(Text, nullable=True)

    campaign = relationship("Campaign", back_populates="posts")
    facebook_history = Column(JSONB, nullable=True)
    instagram_history = Column(JSONB, nullable=True)
    twitter_history = Column(JSONB, nullable=True)
    linkedin_history = Column(JSONB, nullable=True)
    facebook_img_history = Column(JSONB, nullable=True)
    instagram_img_history = Column(JSONB, nullable=True)
    twitter_img_history = Column(JSONB, nullable=True)
    linkedin_img_history = Column(JSONB, nullable=True)
    facebook_hashtags = Column(Text, nullable=True)
    instagram_hashtags = Column(Text, nullable=True)
    twitter_hashtags = Column(Text, nullable=True)
    linkedin_hashtags = Column(Text, nullable=True)
    posted = Column(Boolean, default=False)
    post_posted_date_time = Column(TIMESTAMP, nullable=True)




class CampaignAnalytics(Base):
    __tablename__ = "campaign_analytics"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    campaign_id = Column(
        Integer, ForeignKey("campaigns.id"), nullable=False, unique=True
    )
    impressions = Column(Integer, default=0)
    clicks = Column(Integer, default=0)
    engagement_rate = Column(Integer, default=0)
    conversions = Column(Integer, default=0)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)

    campaign = relationship("Campaign", back_populates="analytics")


# --- Pydantic Models for Campaign Operations ---
class CampaignCreate(BaseModel):
    brand_id: int
    name: str
    description: str = None
    goal: str
    start_date: date
    end_date: date
    tonality: str = None
    target_audience: str = None
    post_goal: str = None  # comma-separated values
    timezone: str = None
    platforms: str = None
    chatgpt_model: str = None
    api_group_ids: str = None


class CampaignUpdateRequest(BaseModel):
    brand_id: int
    name: str
    description: str = None
    goal: str
    start_date: date
    end_date: date
    tonality: str = None
    target_audience: str = None
    post_goal: str = None
    timezone: str = None
    platforms: str = None
    chatgpt_model: str = None
    api_group_ids: str = None
    update_posts: bool = False


class CampaignPostCreate(BaseModel):
    campaign_id: int
    channel: str
    post_type: str
    theme: str = None
    scheduled_date: str = None
    content_ref: str = None


class CampaignPostUpdate(BaseModel):
    id: int
    channel: str
    post_type: str
    theme: str = None
    scheduled_date: str = None
    content_ref: str = None


class CampaignAnalyticsResponse(BaseModel):
    campaign_id: int
    impressions: int
    clicks: int
    engagement_rate: int
    conversions: int


# Define a Pydantic model for brand identity version
class BrandIdentityVersionData(BaseModel):
    # Brand Identity Tab
    brandIdentityName: Optional[str] = None
    brandSlogan: Optional[str] = None
    brandIdentityDescription: Optional[str] = None
    brandMissionStatement: Optional[str] = None
    brandTargetAudience: Optional[str] = None

    # Visual Style Tab
    brandPrimaryColors: Optional[List[str]] = None
    brandSecondaryColors: Optional[List[str]] = None
    brandLogoUpload: Optional[str] = None
    brandFontStyle: Optional[List[str]] = None
    brandCustomFont: Optional[str] = None
    brandImageStyle: Optional[str] = None
    brandDoDontExamples: Optional[str] = None

    # Tone & Voice Tab
    brandVoice: Optional[List[str]] = None
    brandVoiceCustom: Optional[str] = None
    brandWritingStyle: Optional[List[str]] = None
    brandWritingStyleCustom: Optional[str] = None
    brandPersonalityTraits: Optional[str] = None
    brandVocabularyKeywords: Optional[str] = None
    brandAvoidWords: Optional[str] = None

    # Content Preference Tab
    brandContentType: Optional[List[str]] = None
    brandContentTypeCustom: Optional[str] = None
    brandHashtags: Optional[str] = None
    brandCtaStyle: Optional[List[str]] = None
    brandCtaStyleCustom: Optional[str] = None
    brandEmoji: Optional[bool] = False
    brandImgTextRatio: Optional[float] = 50.0

    # Channel Settings Tab
    brandPlatformFocus: Optional[List[str]] = None
    brandPlatformFocusCustom: Optional[str] = None
    brandImgRatio: Optional[str] = None
    brandImgRatioCustom: Optional[str] = None
    brandLogoPlacement: Optional[str] = None
    brandLogoPlacementCustom: Optional[str] = None
    brandHashPrefix: Optional[str] = None

class BrandIdentityVersionCreate(BaseModel):
    id: Optional[str] = None
    version_number: int
    timestamp: str
    user_id: int
    user_name: Optional[str] = None
    is_auto_generated: bool = False
    brand_identity_data: BrandIdentityVersionData
    notes: Optional[str] = None


class BrandCreate(BaseModel):
    current_userid: int
    b_name: str
    detaile_brand: str
    facebook_img_prompt: str | None = None
    instagram_img_prompt: str | None = None
    twitter_img_prompt: str | None = None
    linkedin_img_prompt: str | None = None
    facebookimagecheckbox: Optional[bool] = False
    instagramimagecheckbox: Optional[bool] = False
    twitterimagecheckbox: Optional[bool] = False
    linkedinimagecheckbox: Optional[bool] = False
    # Prompts & guidelines
    general_guidelines: Optional[str] = None
    instagram_prompt: Optional[str] = None
    facebook_prompt: Optional[str] = None
    twitter_prompt: Optional[str] = None
    linkedin_prompt: Optional[str] = None
    # Platform-specific instructions
    instagram_instructions: Optional[str] = None
    facebook_instruction: Optional[str] = None
    linkedin_instruction: Optional[str] = None
    twitter_instruction: Optional[str] = None
    brand_url: Optional[str] = None
    b_facebook_img: Optional[str] = None
    b_insta_img: Optional[str] = None
    b_linkedin_img: Optional[str] = None
    b_twitter_img: Optional[str] = None
    brand_g_name: Optional[str] = None  # newly added fields
    brand_g_slogan: Optional[str] = None
    brand_g_description: Optional[str] = None
    brand_g_mission_statement: Optional[str] = None
    brand_g_target_audience: Optional[str] = None

    brand_p_colors: Optional[str] = None
    brand_s_colors: Optional[str] = None
    brand_logo_upload: Optional[str] = None
    brand_font_style: Optional[str] = None
    brand_image_style: Optional[str] = None
    brand_do_dont: Optional[str] = None

    brand_voice: Optional[str] = None
    brand_writing_style: Optional[str] = None
    brand_personality_traits: Optional[str] = None
    brand_v_keywords: Optional[str] = None
    brand_avoid_words: Optional[str] = None

    brand_content_type: Optional[str] = None
    brand_hashtages: Optional[str] = None
    brand_cta_style: Optional[str] = None
    brand_emoji: bool = False
    brand_img_text_r: float = 0.0

    brand_ploatfrom_f: Optional[str] = None
    brand_img_ratio: Optional[str] = None
    brand_logo_place: Optional[str] = None
    brand_hash_prefix: Optional[str] = None
    cta_style: Optional[str] = None
    facebook_img_guide: Optional[str] = None
    instagram_img_guide: Optional[str] = None
    twitter_img_guide: Optional[str] = None
    linkedin_img_guide: Optional[str] = None
    brand_identity_version: Optional[List[BrandIdentityVersionCreate]] = None
    assigned_users: Optional[str] = None



class BrandUpdate(BaseModel):
    current_userid: int
    brand_id: int
    b_name: str
    detaile_brand: str
    facebook_img_prompt: str | None = None
    instagram_img_prompt: str | None = None
    twitter_img_prompt: str | None = None
    linkedin_img_prompt: str | None = None
    # newly added prompts and fields updated
    general_guidelines: Optional[str] = None
    instagram_prompt: Optional[str] = None
    facebook_prompt: Optional[str] = None
    twitter_prompt: Optional[str] = None
    linkedin_prompt: Optional[str] = None
    # Platform-specific instructions
    instagram_instructions: Optional[str] = None
    facebook_instruction: Optional[str] = None
    linkedin_instruction: Optional[str] = None
    twitter_instruction: Optional[str] = None
    brand_url: Optional[str] = None
    b_facebook_img: Optional[str] = None
    b_insta_img: Optional[str] = None
    b_linkedin_img: Optional[str] = None
    b_twitter_img: Optional[str] = None
    brand_g_name: Optional[str] = None  # newly added fields
    brand_g_slogan: Optional[str] = None
    brand_g_description: Optional[str] = None
    brand_g_mission_statement: Optional[str] = None
    brand_g_target_audience: Optional[str] = None
    brand_p_colors: Optional[str] = None
    brand_s_colors: Optional[str] = None
    brand_logo_upload: Optional[str] = None
    brand_font_style: Optional[str] = None
    brand_image_style: Optional[str] = None
    brand_do_dont: Optional[str] = None
    brand_voice: Optional[str] = None
    brand_writing_style: Optional[str] = None
    brand_personality_traits: Optional[str] = None
    brand_v_keywords: Optional[str] = None
    brand_avoid_words: Optional[str] = None
    brand_content_type: Optional[str] = None
    brand_hashtages: Optional[str] = None
    brand_cta_style: Optional[str] = None
    brand_emoji: Optional[bool] = False  # default is False
    brand_img_text_r: float = 0.0
    brand_ploatfrom_f: Optional[str] = None
    brand_img_ratio: Optional[str] = None
    brand_logo_place: Optional[str] = None
    brand_hash_prefix: Optional[str] = None
    cta_style: Optional[str] = None
    facebook_img_guide: Optional[str] = None
    instagram_img_guide: Optional[str] = None
    twitter_img_guide: Optional[str] = None
    linkedin_img_guide: Optional[str] = None
    brand_identity_version: Optional[List[BrandIdentityVersionCreate]] = None
    assigned_users: Optional[str] = None



class ProductCreate(BaseModel):
    current_userid: int
    brand_id: int
    p_name: str
    p_services: str
    p_detailes: str
    p_url: Optional[str] = None


class ProductUpdate(BaseModel):
    current_userid: int
    product_id: int
    p_name: str
    p_services: str
    p_detailes: str
    p_url: Optional[str] = None


class GetProductRequest(BaseModel):
    current_userid: int
    product_id: int


class GetBrandProductsRequest(BaseModel):
    current_userid: int
    brand_id: int


class DeleteProductRequest(BaseModel):
    current_userid: int
    product_id: int


class DeleteBrandRequest(BaseModel):
    current_userid: int
    brand_id: int


class GetBrandDescRequest(BaseModel):
    current_userid: int
    brand_id: int


class CParameter(Base):
    __tablename__ = "c_parameter"

    paraid = Column(Integer, primary_key=True, index=True, autoincrement=True)
    param_type = Column(Text, nullable=True)
    param_value = Column(Text, nullable=True)


class BICP(Base):
    __tablename__ = "b_icp"

    icp_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ipc_name = Column(Text, nullable=True)
    ipc_description = Column(Text, nullable=True)
    brand_id = Column(Integer, nullable=True)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class CommentSentiment(Base):
    __tablename__ = "comment_sentiments"

    comment_id = Column(String, primary_key=True, index=True)
    platform = Column(String, index=True)
    sentiment = Column(String)
    score = Column(Integer)
    summary = Column(Text)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)


class SocialAuditResult(Base):
    __tablename__ = "social_audit_results"

    id = Column(Integer, primary_key=True, index=True)
    platform = Column(String, nullable=False)
    page_id = Column(String, nullable=False)
    result = Column(JSON, nullable=False)
    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)




class DeleteBrand(Base):
    __tablename__ = "delete_brand"

    delete_brand_id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    brand_id = Column(Integer, nullable=True)
    b_name = Column(String(255), nullable=True)
    detaile_brand = Column(Text, nullable=True)
    b_date = Column(Date, nullable=True)

    fk_company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=True)

    general_guidelines = Column(Text, nullable=True)

    instagram_prompt = Column(Text, nullable=True)
    facebook_prompt = Column(Text, nullable=True)
    twitter_prompt = Column(Text, nullable=True)
    linkedin_prompt = Column(Text, nullable=True)

    instagram_instructions = Column(Text, nullable=True)
    facebook_instruction = Column(Text, nullable=True)
    linkedin_instruction = Column(Text, nullable=True)
    twitter_instruction = Column(Text, nullable=True)

    user_id = Column(Integer, nullable=True)

    facebook_img_prompt = Column(Text, nullable=True)
    instagram_img_prompt = Column(Text, nullable=True)
    twitter_img_prompt = Column(Text, nullable=True)
    linkedin_img_prompt = Column(Text, nullable=True)

    facebookimagecheckbox = Column(Boolean, default=False, nullable=True)
    instagramimagecheckbox = Column(Boolean, default=False, nullable=True)
    twitterimagecheckbox = Column(Boolean, default=False, nullable=True)
    linkedinimagecheckbox = Column(Boolean, default=False, nullable=True)

    brand_url = Column(Text, nullable=True)

    b_facebook_img = Column(Text, nullable=True)
    b_insta_img = Column(Text, nullable=True)
    b_linkedin_img = Column(Text, nullable=True)
    b_twitter_img = Column(Text, nullable=True)

    brand_g_name = Column(Text, nullable=True)
    brand_g_slogan = Column(Text, nullable=True)
    brand_g_description = Column(Text, nullable=True)
    brand_g_mission_statement = Column(Text, nullable=True)
    brand_g_target_audience = Column(Text, nullable=True)

    brand_p_colors = Column(Text, nullable=True)
    brand_s_colors = Column(Text, nullable=True)
    brand_logo_upload = Column(Text, nullable=True)
    brand_font_style = Column(Text, nullable=True)
    brand_image_style = Column(Text, nullable=True)
    brand_do_dont = Column(Text, nullable=True)

    brand_voice = Column(Text, nullable=True)
    brand_writing_style = Column(Text, nullable=True)
    brand_personality_traits = Column(Text, nullable=True)
    brand_v_keywords = Column(Text, nullable=True)
    brand_avoid_words = Column(Text, nullable=True)
    brand_content_type = Column(Text, nullable=True)
    brand_hashtages = Column(Text, nullable=True)

    brand_cta_style = Column(Text, nullable=True)
    brand_emoji = Column(Boolean, default=False, nullable=True)
    brand_img_text_r = Column(Float, default=0.0, nullable=True)

    brand_ploatfrom_f = Column(Text, nullable=True)
    brand_img_ratio = Column(Text, nullable=True)
    brand_logo_place = Column(Text, nullable=True)
    brand_hash_prefix = Column(Text, nullable=True)

    cta_style = Column(Text, nullable=True)

    facebook_img_guide = Column(Text, nullable=True)
    instagram_img_guide = Column(Text, nullable=True)
    twitter_img_guide = Column(Text, nullable=True)
    linkedin_img_guide = Column(Text, nullable=True)

    brand_identity_version = Column(JSONB, nullable=True)




class DeleteCompany(Base):
    __tablename__ = "delete_companies"

    # ✅ New auto-increment primary key
    deleted_company_id = Column(
        Integer, primary_key=True, index=True, autoincrement=True
    )

    company_id = Column(Integer, nullable=True)

    company_name = Column(String(255), nullable=True)
    company_type = Column(String(100), nullable=True)
    description = Column(String(255), nullable=True)

    active = Column(Boolean, nullable=True)

    date_created = Column(TIMESTAMP(timezone=True), nullable=True)
    date_last_updated = Column(TIMESTAMP(timezone=True), nullable=True)

    input_text_token = Column(JSONB, nullable=True)
    output_text_token = Column(JSONB, nullable=True)
    input_img_token = Column(JSONB, nullable=True)
    output_img_token = Column(JSONB, nullable=True)


#ANNISHA

#ANNISHA

class AIGeneration(Base):
    __tablename__ = "ai_generation"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, index=True)  # ADD THIS LINE (from user request)
    user_id = Column(Integer, nullable=False)
    user_name = Column(String(100), nullable=False)

    media_type = Column(String(20), nullable=False)   # image / video
    generation_type = Column(String(30), nullable=False)

    description = Column(Text)
    negative_prompt = Column(Text)

    image_style = Column(String(100))
    brand = Column(String(100))
    aspect_ratio = Column(String(20))
    reference_images = Column(ARRAY(Text), default=list)  # FIX THIS

    duration_seconds = Column(Integer)
    camera_control = Column(String(50))
    audio = Column(String(20))
    reference_videos = Column(ARRAY(Text), default=list)  #  FIX THIS

    output_file = Column(Text, nullable=False)

    created_at = Column(TIMESTAMP, server_default=func.now())
        # AUTO DATE & TIME
    created_at = Column(TIMESTAMP, server_default=func.now())
    generated_at = Column(TIMESTAMP, server_default=func.now())
    image_generation_model = Column(String(100))

    # Plan Management Models
class Plan(Base):
    __tablename__ = "plans"

    plan_id = Column(Integer, primary_key=True, index=True)
    plan_name = Column(String(100), nullable=False, unique=True)
    active = Column(Boolean, default=True)
    max_users = Column(Integer, nullable=False)
    max_monthly_posts = Column(Integer, nullable=False)
    max_monthly_image_credits = Column(Integer, nullable=False)
    currency = Column(String(10), nullable=False)
    price = Column(Float, nullable=False)
    created_at = Column(TIMESTAMP, default=func.current_timestamp())


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(Integer, ForeignKey("aus_users.user_id"), nullable=False)
    company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=False)
    plan_id = Column(Integer, ForeignKey("plans.plan_id"), nullable=True)
    plan_name = Column(String(100))
    account_email_id = Column(String(255), nullable=False)
    razorpay_id = Column(String(100))  # For one-time payments
    razorpay_subscription_id = Column(String(100))  # For recurring subscriptions
    razorpay_plan_id = Column(String(100))  # Razorpay plan ID for subscriptions
    account_start_date = Column(TIMESTAMP, nullable=False, default=func.current_timestamp())
    account_country = Column(String(50))
    account_frequency = Column(String(50), nullable=False)  # 'Monthly' or 'Annual'
    last_renewal_at = Column(TIMESTAMP)
    next_renewal_at = Column(TIMESTAMP)
    last_payment_transaction_id = Column(String(100))
    payment_status = Column(String(50), default='Upcoming')  # 'Paid', 'Upcoming', 'Overdue'
    account_active = Column(Boolean, default=True)
    account_status = Column(String(50), default='Active')  # 'Active', 'User-Cancelled', etc.
    auto_renew = Column(Boolean, default=False)  # Enable/disable auto-renewal
    current_month_post_count = Column(Integer, default=0)
    current_period_credit_consumed = Column(Integer, default=0)
    created_at = Column(TIMESTAMP, default=func.current_timestamp())
    updated_at = Column(TIMESTAMP, default=func.current_timestamp())

    # Relationships
    plan = relationship("Plan", backref="subscriptions")
    user = relationship("ausUser", backref="subscriptions")
    company = relationship("Company", backref="subscriptions")



# Transaction Management Models
class Transaction(Base):
    __tablename__ = "transactions"

    transaction_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey("aus_users.user_id"), nullable=False)
    company_id = Column(Integer, ForeignKey("companies.company_id"), nullable=False)

    transaction_date_time = Column(TIMESTAMP(timezone=True), server_default=func.current_timestamp())
    payment_amount = Column(DECIMAL(10, 2), nullable=False)
    currency = Column(String(3), server_default="INR")

    ip_address = Column(INET, nullable=True)
    country = Column(String(100), nullable=True)
    city = Column(String(100), nullable=True)

    payment_mode = Column(String(50), nullable=True)
    razorpay_payment_id = Column(String(255), nullable=True)
    razorpay_order_id = Column(String(255), nullable=True)
    razorpay_signature = Column(String(500), nullable=True)

    payment_status = Column(String(50), server_default="pending")
    payment_method = Column(String(100), nullable=True)
    bank = Column(String(100), nullable=True)
    wallet = Column(String(100), nullable=True)
    card_id = Column(String(100), nullable=True)

    international = Column(Boolean, server_default="false")
    fee = Column(DECIMAL(8, 2), nullable=True)
    tax = Column(DECIMAL(8, 2), nullable=True)

    error_code = Column(String(100), nullable=True)
    error_description = Column(Text, nullable=True)

    created_at = Column(TIMESTAMP, server_default=func.current_timestamp())
    updated_at = Column(TIMESTAMP, server_default=func.current_timestamp(), onupdate=func.current_timestamp())

    # Relationships
    user = relationship("ausUser", backref="transactions")
    company = relationship("Company", backref="transactions")



# ======== PYDANTIC MODELS ========
from pydantic import BaseModel
from decimal import Decimal
from typing import Optional
from datetime import datetime

# Transaction Pydantic Models
class TransactionCreate(BaseModel):
    account_id: int
    company_id: int
    payment_amount: Decimal
    currency: str = "INR"
    ip_address: Optional[str] = None
    country: Optional[str] = None
    city: Optional[str] = None
    payment_mode: Optional[str] = None
    razorpay_payment_id: Optional[str] = None
    razorpay_order_id: Optional[str] = None
    razorpay_signature: Optional[str] = None
    payment_status: str = "pending"
    payment_method: Optional[str] = None
    bank: Optional[str] = None
    wallet: Optional[str] = None
    card_id: Optional[str] = None
    international: bool = False
    fee: Optional[Decimal] = None
    tax: Optional[Decimal] = None
    error_code: Optional[str] = None
    error_description: Optional[str] = None

class TransactionResponse(BaseModel):
    transaction_id: int
    account_id: int
    company_id: int
    transaction_date_time: datetime
    payment_amount: Decimal
    currency: str
    payment_status: str
    razorpay_payment_id: Optional[str] = None
    razorpay_order_id: Optional[str] = None
    payment_method: Optional[str] = None

    class Config:
        from_attributes = True

