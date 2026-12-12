from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import Conversation, Message, ConversationMetadata
from .serializers import (
    ConversationSerializer, 
    ConversationListSerializer,
    MessageSerializer
)
import re

VALID_MESSAGE_TYPES = {choice for choice, _ in Message.MESSAGE_TYPE_CHOICES}
MAX_PAGE_SIZE = 200


def _metadata_for(conversation):
    """Return the conversation's metadata row, creating it if missing (e.g. admin-created rows)."""
    metadata, _ = ConversationMetadata.objects.get_or_create(conversation=conversation)
    return metadata


def _parse_timestamp(value):
    """Accept ISO strings from the frontend; fall back to now() for missing/invalid values."""
    if not value:
        return timezone.now()
    parsed = parse_datetime(str(value))
    if parsed is None:
        return timezone.now()
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


def _not_found():
    return Response({'success': False, 'error': 'Conversation not found'}, status=status.HTTP_404_NOT_FOUND)


def generate_conversation_title(first_message_content):
    """Generate a conversation title from the first user message"""
    # Take first 50 characters and clean it up
    title = first_message_content.strip()[:50]
    
    # Remove extra whitespace
    title = re.sub(r'\s+', ' ', title)
    
    # Add ellipsis if truncated
    if len(first_message_content) > 50:
        title += '...'
    
    return title


@api_view(['GET'])
def list_conversations(request):
    """
    List all conversations with pagination
    
    Query Parameters:
        - archived: Filter by archived status (true/false)
        - limit: Number of results (default 50)
        - offset: Pagination offset (default 0)
    """
    try:
        # Get query parameters
        is_archived = request.GET.get('archived', 'false').lower() == 'true'
        try:
            limit = max(1, min(int(request.GET.get('limit', 50)), MAX_PAGE_SIZE))
            offset = max(0, int(request.GET.get('offset', 0)))
        except ValueError:
            return Response({'success': False, 'error': 'limit and offset must be integers'},
                            status=status.HTTP_400_BAD_REQUEST)
        
        # Query conversations
        conversations = Conversation.objects.filter(is_archived=is_archived)
        total_count = conversations.count()
        
        # Apply pagination
        conversations = conversations[offset:offset + limit]
        
        # Serialize
        serializer = ConversationListSerializer(conversations, many=True)
        
        return Response({
            'success': True,
            'conversations': serializer.data,
            'total_count': total_count,
            'limit': limit,
            'offset': offset
        })
        
    except Exception as e:
        return Response({
            'success': False,
            'error': f'Failed to list conversations: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def get_conversation(request, conversation_id):
    """
    Get a specific conversation with all messages
    """
    try:
        conversation = get_object_or_404(Conversation, id=conversation_id)
        serializer = ConversationSerializer(conversation)
        
        return Response({
            'success': True,
            'conversation': serializer.data
        })
        
    except Http404:
        return _not_found()
    except Exception as e:
        return Response({
            'success': False,
            'error': f'Failed to get conversation: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def create_conversation(request):
    """
    Create a new conversation
    
    Request Body:
        {
            "title": "Optional custom title",
            "first_message": "Initial user message (optional)"
        }
    """
    try:
        title = request.data.get('title', '')
        first_message = request.data.get('first_message', '')
        
        # Create conversation
        conversation = Conversation.objects.create(
            title=title if title else 'New Conversation'
        )
        
        # Create metadata
        ConversationMetadata.objects.create(conversation=conversation)
        
        # Add first message if provided
        if first_message:
            Message.objects.create(
                conversation=conversation,
                message_type='user',
                content=first_message
            )
            
            # Update title based on first message if no custom title
            if not title:
                conversation.title = generate_conversation_title(first_message)
                conversation.save()
        
        serializer = ConversationSerializer(conversation)
        
        return Response({
            'success': True,
            'conversation': serializer.data
        }, status=status.HTTP_201_CREATED)
        
    except Exception as e:
        return Response({
            'success': False,
            'error': f'Failed to create conversation: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def add_message(request, conversation_id):
    """
    Add a message to an existing conversation
    
    Request Body:
        {
            "message_type": "user" | "assistant",
            "content": "Message content",
            "model_name": "Optional AI model name",
            "finish_reason": "Optional finish reason",
            "tokens_used": 0,
            "session_id": "Optional session ID"
        }
    """
    try:
        conversation = get_object_or_404(Conversation, id=conversation_id)
        
        # Extract message data
        message_type = request.data.get('message_type', 'user')
        content = request.data.get('content', '')
        
        if not content:
            return Response({
                'success': False,
                'error': 'Message content is required'
            }, status=status.HTTP_400_BAD_REQUEST)
        if message_type not in VALID_MESSAGE_TYPES:
            return Response({
                'success': False,
                'error': f'message_type must be one of {sorted(VALID_MESSAGE_TYPES)}'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Create message
        message = Message.objects.create(
            conversation=conversation,
            message_type=message_type,
            content=content,
            model_name=request.data.get('model_name'),
            finish_reason=request.data.get('finish_reason'),
            tokens_used=request.data.get('tokens_used'),
            session_id=request.data.get('session_id')
        )
        
        # Update conversation title if this is the first user message
        if conversation.messages.count() == 1 and message_type == 'user':
            if conversation.title == 'New Conversation':
                conversation.title = generate_conversation_title(content)
                conversation.save()
        
        # Update metadata
        metadata = _metadata_for(conversation)
        metadata.total_messages = conversation.messages.count()
        if message.tokens_used:
            metadata.total_tokens += message.tokens_used
        metadata.save()
        
        serializer = MessageSerializer(message)
        
        return Response({
            'success': True,
            'message': serializer.data
        }, status=status.HTTP_201_CREATED)
        
    except Http404:
        return _not_found()
    except Exception as e:
        return Response({
            'success': False,
            'error': f'Failed to add message: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['PUT'])
def update_conversation(request, conversation_id):
    """
    Update conversation metadata
    
    Request Body:
        {
            "title": "New title",
            "is_archived": true/false,
            "resolution_status": "resolved" | "unresolved" | "in_progress"
        }
    """
    try:
        conversation = get_object_or_404(Conversation, id=conversation_id)
        
        # Update fields
        if 'title' in request.data:
            conversation.title = request.data['title']
        
        if 'is_archived' in request.data:
            conversation.is_archived = str(request.data['is_archived']).lower() in ('true', '1')
        
        conversation.save()
        
        # Update metadata
        if 'resolution_status' in request.data:
            metadata = _metadata_for(conversation)
            metadata.resolution_status = request.data['resolution_status']
            metadata.save()
        
        serializer = ConversationSerializer(conversation)
        
        return Response({
            'success': True,
            'conversation': serializer.data
        })
        
    except Http404:
        return _not_found()
    except Exception as e:
        return Response({
            'success': False,
            'error': f'Failed to update conversation: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['DELETE'])
def delete_conversation(request, conversation_id):
    """
    Delete a conversation and all its messages
    """
    try:
        conversation = get_object_or_404(Conversation, id=conversation_id)
        conversation.delete()
        
        return Response({
            'success': True,
            'message': 'Conversation deleted successfully'
        })
        
    except Http404:
        return _not_found()
    except Exception as e:
        return Response({
            'success': False,
            'error': f'Failed to delete conversation: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def save_conversation_bulk(request):
    """
    Save an entire conversation in one request (useful for auto-save)
    
    Request Body:
        {
            "conversation_id": "uuid (optional, create new if not provided)",
            "title": "Conversation title",
            "messages": [
                {
                    "type": "user",
                    "content": "...",
                    "timestamp": "ISO datetime",
                    "model": "...",
                    "finishReason": "...",
                    "usage": {...}
                }
            ]
        }
    """
    try:
        conversation_id = request.data.get('conversation_id')
        title = request.data.get('title', 'New Conversation')
        messages_data = request.data.get('messages', [])
        
        if not messages_data:
            return Response({
                'success': False,
                'error': 'No messages provided'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        with transaction.atomic():
            conversation = None
            if conversation_id:
                try:
                    conversation = Conversation.objects.get(id=conversation_id)
                    # Replace existing messages with the client's full copy
                    conversation.messages.all().delete()
                except (Conversation.DoesNotExist, ValueError, DjangoValidationError):
                    conversation = None
            if conversation is None:
                conversation = Conversation.objects.create(title=title or 'New Conversation')

            total_tokens = 0
            for msg_data in messages_data:
                if not isinstance(msg_data, dict):
                    continue
                usage = msg_data.get('usage') or {}
                tokens = usage.get('total_tokens') or 0 if isinstance(usage, dict) else 0
                total_tokens += tokens
                message_type = msg_data.get('type', 'user')
                Message.objects.create(
                    conversation=conversation,
                    message_type=message_type if message_type in VALID_MESSAGE_TYPES else 'user',
                    content=msg_data.get('content') or '',
                    timestamp=_parse_timestamp(msg_data.get('timestamp')),
                    model_name=msg_data.get('model'),
                    finish_reason=msg_data.get('finishReason'),
                    tokens_used=tokens,
                    session_id=msg_data.get('session_id')
                )

            # Title from the first user message when no custom title was given
            if conversation.title == 'New Conversation':
                first_user_msg = next(
                    (m for m in messages_data if isinstance(m, dict) and m.get('type') == 'user'), None
                )
                if first_user_msg:
                    conversation.title = generate_conversation_title(first_user_msg.get('content', ''))
            conversation.save()  # also bumps updated_at so the history list re-orders

            metadata = _metadata_for(conversation)
            metadata.total_messages = conversation.messages.count()
            metadata.total_tokens = total_tokens
            metadata.save()

        serializer = ConversationSerializer(conversation)
        
        return Response({
            'success': True,
            'conversation': serializer.data
        }, status=status.HTTP_201_CREATED)
        
    except Exception as e:
        return Response({
            'success': False,
            'error': f'Failed to save conversation: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
