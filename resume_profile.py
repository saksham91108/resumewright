"""Shared validation for editable drafts, service responses and exports."""
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_max_length=30000)


class Education(Record):
    degree: str = ""
    institution: str = ""
    years: str = ""


class Job(Record):
    title: str = ""
    company: str = ""
    duration: str = ""
    description: str = ""


class Project(Record):
    title: str = ""
    description: str = ""
    technologies: list[str] = Field(default_factory=list, max_length=200)


class Contact(Record):
    email: str = ""
    phone: str = ""
    github: str = ""
    linkedin: str = ""


class Content(Record):
    headline: str = ""
    summary: str = ""
    skills: list[str] = Field(default_factory=list, max_length=500)
    education: list[Education] = Field(default_factory=list, max_length=100)
    experience: list[Job] = Field(default_factory=list, max_length=100)
    projects: list[Project] = Field(default_factory=list, max_length=100)
    achievements: list[str] = Field(default_factory=list, max_length=200)

    @field_validator("skills", "achievements")
    @classmethod
    def unique_values(cls, values):
        return list(dict.fromkeys(x for x in values if x))

    @field_validator("experience", "education", "projects")
    @classmethod
    def nonempty_rows(cls, rows):
        return [row for row in rows if any(row.model_dump().values())]


class Profile(Content):
    name: str = ""
    contact: Contact = Field(default_factory=Contact)
