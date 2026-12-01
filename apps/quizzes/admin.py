from django.contrib import admin

from .models import AiUsage, Option, Question, Quiz, QuizAttempt


class OptionInline(admin.TabularInline):
    model = Option
    extra = 0


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 0


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ['title', 'course', 'lesson', 'created_at']
    search_fields = ['title', 'course__title']
    inlines = [QuestionInline]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ['text', 'type', 'quiz', 'points']
    inlines = [OptionInline]


@admin.register(QuizAttempt)
class QuizAttemptAdmin(admin.ModelAdmin):
    list_display = ['quiz', 'student', 'score', 'max_score', 'created_at']
    list_filter = ['quiz']


@admin.register(AiUsage)
class AiUsageAdmin(admin.ModelAdmin):
    """AI sarfi (faqat o'qish): kim, qaysi xizmat, qaysi model, token va taxminiy USD. Ro'yxat tepasida shu oy bo'yicha o'qituvchilar jadvali."""

    list_display = ('created_at', 'user', 'feature', 'model', 'prompt_tokens', 'completion_tokens', 'cost_usd')
    list_filter = ('feature', 'model', 'created_at')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'ref')
    date_hierarchy = 'created_at'
    change_list_template = 'admin/quizzes/aiusage/change_list.html'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        from django.db.models import Count, Sum

        from . import ai_usage

        month = (
            AiUsage.objects.filter(created_at__gte=ai_usage.month_start())
            .values('user__username', 'feature')
            .annotate(calls=Count('id'), tokens=Sum('total_tokens'), usd=Sum('cost_usd'))
            .order_by('-usd')[:30]
        )
        cap = ai_usage.cap_usd()
        extra_context = {**(extra_context or {}), 'month_rows': list(month), 'cap': cap or None}
        return super().changelist_view(request, extra_context=extra_context)
