from django.urls import path

from . import views

app_name = 'messaging'

urlpatterns = [
    path('', views.inbox, name='inbox'),
    path('new/<int:user_id>/', views.start_conversation, name='start'),
    path('<int:pk>/', views.conversation, name='conversation'),
    path('<int:pk>/updates/', views.conversation_updates, name='updates'),
]
