from rest_framework import serializers
from .models import WasteCategory, PickupRequest
from users.serializers import CustomUserSerializer

class WasteCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = WasteCategory
        fields = ['id', 'name', 'carbon_multiplier', 'points_multiplier']

class PickupRequestSerializer(serializers.ModelSerializer): 
    user = CustomUserSerializer(read_only=True)
    recycler = CustomUserSerializer(read_only=True)
    category_detail = WasteCategorySerializer(source='category', read_only=True)

    class Meta:
        model = PickupRequest
        fields = ['id', 'user', 'recycler', 'category', 'category_detail', 'estimated_weight', 'actual_weight', 'pickup_address', 'latitude', 'longitude', 'status', 'created_at', 'updated_at']
        read_only_fields = ['id', 'user', 'recycler', 'created_at', 'updated_at']

    def validate_estimated_weight(self, value):
        if value <= 0:
            raise serializers.ValidationError("Estimated weight must be greater than zero.")
        return value
    def validate(self, attrs):
        instance = self.instance 
        status_value = attrs.get('status', instance.status if instance else None)
        actual_weight_value = attrs.get('actual_weight', instance.actual_weight if instance else None)
        
        if status_value == 'COLLECTED':
            if actual_weight_value is None:
                raise serializers.ValidationError({"actual_weight": "Actual weight is required when status is set to COLLECTED."})
            if float(actual_weight_value) <= 0:
                raise serializers.ValidationError({"actual_weight": "Actual weight must be greater than zero."})
        return attrs
# class PickupRequestUpdateSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = PickupRequest
#         fields =['status', 'actual_weight']
    
#     def validate(self, attrs):
#         status_value = attrs.get('status')
#         actual_weight_value = attrs.get('actual_weight')
#         if status_value == 'COLLECTED' and actual_weight_value is None:
#             raise serializers.ValidationError ( 
#                 {"actual_weight": "Actual weight is required when status is set to COLLECTED."}
#             )
#         if actual_weight_value is not None and actual_weight_value <=0:
#             raise serializers.ValidationError(
#                 {"actual_weight": "Actual weight must be greater than zero."}
#             )
#         return attrs