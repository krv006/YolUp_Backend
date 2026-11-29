from django.contrib import admin
from django.db.models import Count, Q

from .models import FaqItem, HelpArticleFeedback, HelpConfig, HelpVideo, SupportAttachment, SupportMessage, SupportTicket


class AttachmentInline(admin.TabularInline):
    model = SupportAttachment
    extra = 0
    readonly_fields = ('name', 'size', 'mime')
    fields = ('name', 'size', 'mime', 'file')


class MessageInline(admin.TabularInline):
    model = SupportMessage
    extra = 0
    show_change_link = True


@admin.register(SupportMessage)
class SupportMessageAdmin(admin.ModelAdmin):
    list_display = ('ticket', 'author', 'from_staff', 'created_at')
    inlines = [AttachmentInline]


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ('number', 'subject', 'category', 'user', 'status', 'rating_stars', 'updated_at')
    list_filter = ('status', 'category', 'rating_stars')
    search_fields = ('subject', 'number', 'user__username')
    readonly_fields = ('number', 'device_info', 'user_seen_at', 'rating_stars', 'rating_tags', 'rating_comment')
    inlines = [MessageInline]


@admin.register(HelpVideo)
class HelpVideoAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'role', 'order', 'is_active')
    list_filter = ('category', 'role', 'is_active')


@admin.register(FaqItem)
class FaqItemAdmin(admin.ModelAdmin):
    list_display = ('question', 'role', 'order', 'is_active')


@admin.register(HelpConfig)
class HelpConfigAdmin(admin.ModelAdmin):
    """Bitta qator: kontaktlar, ish vaqti, fayl chegarasi (`GET /help/config/`)."""

    def has_add_permission(self, request):
        return not HelpConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(HelpArticleFeedback)
class HelpArticleFeedbackAdmin(admin.ModelAdmin):
    """«Maqola foydali bo'ldimi?» javoblari. Maqola bo'yicha statistika: ro'yxat tepasida filtr, `article` bo'yicha guruhlash uchun
    pastdagi sarlavhaga qarang (foydali/foydasiz soni)."""

    list_display = ('article', 'helpful', 'reason', 'comment', 'language', 'user', 'updated_at')
    list_filter = ('helpful', 'reason', 'article', 'language')
    search_fields = ('article', 'comment')
    change_list_template = 'admin/support/helparticlefeedback/change_list.html'

    def changelist_view(self, request, extra_context=None):
        stats = (
            HelpArticleFeedback.objects.values('article')
            .annotate(total=Count('id'), helpful_count=Count('id', filter=Q(helpful=True)))
            .order_by('-total')[:30]
        )
        extra_context = {**(extra_context or {}), 'article_stats': [
            {'article': row['article'], 'total': row['total'], 'helpful': row['helpful_count'], 'not_helpful': row['total'] - row['helpful_count']}
            for row in stats
        ]}
        return super().changelist_view(request, extra_context=extra_context)
