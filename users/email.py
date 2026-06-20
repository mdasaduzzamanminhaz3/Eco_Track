from djoser import email
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.conf import settings as django_settings
from django.conf import settings as django_settings
class ActivationEmail(email.ActivationEmail):
    template_name='email/activation.html'

class ConfirmationEmail(email.ConfirmationEmail):
    template_name = 'emails/confirmation.html'

    def get_subject(self):
        return "Account Verified Successfully! Welcome to EcoTrack"

    def send(self, to, context=None):
        
        if context is None:
            context = self.get_context_data()

        
        html_content = render_to_string(self.template_name, context)
        
        
        subject = self.get_subject()
        from_email = getattr(django_settings, 'DEFAULT_FROM_EMAIL', 'no-reply@ecotrack.com')
        
        
        text_content = "Your account has been successfully verified. Welcome to EcoTrack!"
        
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=from_email,
            to=to
        )
        
        msg.attach_alternative(html_content, "text/html")
        
       
        msg.send()

class PasswordResetEmail(email.PasswordResetEmail):
    template_name = 'emails/password_reset.html'