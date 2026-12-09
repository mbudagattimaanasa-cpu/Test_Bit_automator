using UnityEngine;

[RequireComponent(typeof(Collider2D))]
public class KeyPickup : MonoBehaviour
{
    bool _consumed;

    void OnTriggerEnter2D(Collider2D other)
    {
        if (_consumed || other.GetComponent<PlayerMovement>() == null)
            return;
        var game = GameManager.Instance;
        if (game == null)
            return;
        game.NotifyKeyContact();
        if (game.HasKey)
        {
            _consumed = true;
            gameObject.SetActive(false);
        }
    }
}
