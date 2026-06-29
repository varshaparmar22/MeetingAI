from fastapi import HTTPException, status

class MeetingMindException(Exception):
    """Base exception for MeetingMind AI"""
    pass

class UserAlreadyExistsException(MeetingMindException):
    pass

class InvalidCredentialsException(MeetingMindException):
    pass

class WorkspaceAccessDeniedException(MeetingMindException):
    pass

class EntityNotFoundException(MeetingMindException):
    pass
